"""
bridgecad_draw.booklet — 11-sheet DXF package generator.

Sheet manifest:
  Sheet 1   PLAN VIEW                       sheet1_plan
  Sheet 2   LONGITUDINAL SECTION            sheet2_long_section
  Sheet 3   CROSS SECTION (MID-SPAN)        sheet3_cross_section
  Sheet 4   FOUNDATION DETAILS              sheet4_foundation
  Sheet 5   PIER & ABUTMENT DETAILS         sheet5_pier_abutment_details
  Sheet 5A  ENLARGED PIER DETAILS           sheet5_enlarged_details (pier)
  Sheet 5B  ENLARGED ABUTMENT DETAILS       sheet5_enlarged_details (abutment)
  Sheet 6   BEARINGS & JOINTS SCHEDULE      sheet6_bearings_joints
  Sheet 7   BILL OF QUANTITIES              sheet7_bill_of_quantities
  Sheet 8   SIDE & END ELEVATIONS           sheet8_side_elevations
  Sheet 9   REINFORCEMENT SCHEDULE          sheet9_reinforcement

EP-2026-12 changes (applied):
  • Sheets 5A and 5B added to the manifest.
  • Single-scale sheets use native dimensions with the conversion factor
    derived from the scale printed on the sheet. Mixed-scale and schematic
    sheets retain the dimensions supplied by their generators.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# A missing optional dependency (ezdxf) makes every sheet fail identically, so a
# naive per-sheet warning prints the same line 8 times and buries any real
# failure. Warn once for the first sheet, then drop to debug — the full
# per-sheet trace stays available at -v.
_missing_dep_warned = False

_SINGLE_SCALE_CAPTION = re.compile(r"SCALE:\s*1\s*:\s*([1-9]\d*)", re.IGNORECASE)


class PackageGenerationError(RuntimeError):
    """Raised when one or more GAD sheets fail to generate.

    A partial package that is silently returned as success produces a ZIP or
    drawing folder that is missing a sheet with no signal to the caller. The
    failure of even a single sheet is therefore fatal: callers (API, CLI,
    export orchestrator) surface it instead of shipping an incomplete set.
    """

    def __init__(self, failures: dict[str, str]) -> None:
        self.failures = dict(failures)
        detail = "; ".join(f"Sheet {no}: {msg}" for no, msg in failures.items())
        super().__init__(
            f"{len(self.failures)} of {len(_SHEET_MANIFEST)} GAD sheets failed — {detail}"
        )


# Each entry: (sheet_id, module_attr, filename_stem, default_scale, part)
#
# ``sheet_id``    — string identifier used in error messages and spec keys
# ``module_attr`` — bridgecad_draw sub-module name
# ``stem``        — output filename stem (prefix_<stem>.dxf)
# ``default_scale`` — None → sheet picks own rung; int → passed as scale_denom
# ``part``        — extra kwarg for sheets that generate more than one variant
#                   (sheet5_enlarged_details uses part="pier"/"abutment");
#                   None for all other sheets
#
# A ``None`` default_scale means "let the sheet pick its own scale": the plan (1),
# long section (2), cross section (3), pier & abutment details (5), and end
# elevations (8) each resolve their own rung.  Sheet 4 (foundation) is pinned
# at 1:50.  Sheets 6, 7 and 9 are schedules (NTS).
_SHEET_MANIFEST = [
    ("1",   "sheet1_plan",                 "Sheet1_Plan",            None, None),
    ("2",   "sheet2_long_section",         "Sheet2_LongSection",     None, None),
    ("3",   "sheet3_cross_section",        "Sheet3_CrossSection",    None, None),
    ("4",   "sheet4_foundation",           "Sheet4_Foundation",      50,   None),
    ("5",   "sheet5_pier_abutment_details","Sheet5_PierAbutment",    None, None),
    ("5A",  "sheet5_enlarged_details",     "Sheet5A_PierEnlarged",   None, "pier"),
    ("5B",  "sheet5_enlarged_details",     "Sheet5B_AbutEnlarged",   None, "abutment"),
    ("6",   "sheet6_bearings_joints",      "Sheet6_BearingsJoints",  20,   None),
    ("7",   "sheet7_bill_of_quantities",   "Sheet7_BOQ",             1,    None),
    ("8",   "sheet8_side_elevations",      "Sheet8_SideElevations",  None, None),
    ("9",   "sheet9_reinforcement",        "Sheet9_Reinforcement",   1,    None),
]

#: Public, stable view of the sheet manifest — the single source of truth for
#: "how many sheets does a GAD package contain" and for resolving a sheet id.
#: Callers (API preview, UI counters, tests) MUST import this rather than
#: hard-coding a count: adding a sheet (as EP-2026-12 did for 5A/5B) otherwise
#: silently drifts every hard-coded number out of step with the generator.
SHEET_MANIFEST: tuple[tuple[str, str, str, int | None, str | None], ...] = tuple(_SHEET_MANIFEST)

#: Convenience: the number of DXF files a complete package emits.
SHEET_COUNT: int = len(SHEET_MANIFEST)


def resolve_sheet(sheet: str) -> tuple[str, str, str, int | None, str | None] | None:
    """Return the manifest row whose sheet id is *sheet* (e.g. ``"5"``, ``"5A"``).

    Comparison is string-normalised so an integer path/query parameter and the
    string manifest id agree.  Returns ``None`` when the id is unknown.
    """
    key = str(sheet).strip().upper()
    return next((row for row in SHEET_MANIFEST if row[0] == key), None)


def _apply_native_dims(path: Path, scale_denom: int | None) -> None:
    """Convert only a plain single-scale caption or an explicit known scale.

    Mixed-axis, suffixed, and embedded captions retain their authored labels.
    In particular, a vertical exaggeration suffix does not establish a scale
    that applies to every dimension on the sheet.
    """
    try:
        import ezdxf

        from .dim_style import DimStyleConfig, apply_native_dimensions

        doc = ezdxf.readfile(str(path))
        modelspace = doc.modelspace()
        if not modelspace.query("DIMENSION"):
            return
        if scale_denom is None:
            captions = [
                entity.dxf.text.strip() for entity in modelspace.query('TEXT')
                if entity.dxf.text.strip().upper().startswith("SCALE:")
            ]
            scale = _SINGLE_SCALE_CAPTION.fullmatch(captions[0]) if len(captions) == 1 else None
            if scale is None:
                logger.info("Authored dimension labels retained on %s (no single title scale)", path.name)
                return
            scale_denom = int(scale.group(1))
        n = apply_native_dimensions(doc, DimStyleConfig(units="m", decimals=3), scale_denom)
        if n:
            doc.saveas(str(path))
            logger.debug("Native dims applied to %s: %d entities converted", path.name, n)
    except Exception as exc:
        logger.debug("Native dim pass skipped for %s: %s", path.name, exc)


def generate_package(
    project: Any,
    output_dir: str | Path,
    prefix: str = "GAD",
    scale_denom: int | None = None,
) -> list[Path]:
    """Generate all 11 GAD sheets for *project*.

    Parameters
    ----------
    project : BridgeProject
    output_dir : str | Path
        Directory where DXF files are saved.
    prefix : str
        Filename prefix  (e.g. ``"GAD"`` → ``GAD_Sheet1_Plan.dxf``)
    scale_denom : int | None
        Plot-scale denominator.  ``None`` (default) uses each sheet's own
        standard scale from the manifest.  An int overrides every sheet with
        that denominator.

    Returns
    -------
    list[Path]
        Paths of the generated DXF files, one per manifest entry.

    Raises
    ------
    PackageGenerationError
        If any sheet fails to generate.  A partial package is never returned.
    """
    import importlib

    global _missing_dep_warned

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    results: list[Path] = []
    failures: dict[str, str] = {}

    for sheet_id, mod_attr, stem, sheet_scale, part in _SHEET_MANIFEST:
        sc = sheet_scale if scale_denom is None else scale_denom
        out_path = out / f"{prefix}_{stem}.dxf"
        try:
            mod = importlib.import_module(f".{mod_attr}", package="bridgecad_draw")
            if part is not None:
                # Modules with a 'part' argument (e.g. sheet5_enlarged_details)
                p = mod.generate(project, out_path, part=part)
            else:
                p = mod.generate(project, out_path, scale_denom=sc)
            # Generators can fit the drawing to a different scale or use two axes.
            _apply_native_dims(p, None)
            # Write barrier: a returned path must name a real, non-empty DXF
            # before it enters the package — callers stat() these paths
            # immediately and a vanished/empty sheet must fail here, loudly,
            # instead of surfacing later as a FileNotFoundError.
            if not p.is_file() or p.stat().st_size == 0:
                raise RuntimeError(f"generator returned missing/empty file: {p}")
            results.append(p)
            logger.info(
                "Sheet %s (%s) → %s  (%d KB)", sheet_id, stem, p.name, p.stat().st_size // 1024
            )
        except Exception as exc:
            failures[sheet_id] = f"{type(exc).__name__}: {exc}"
            # Only the optional-dependency case is de-duplicated. A genuine
            # ImportError inside a sheet module stays a loud per-sheet warning.
            if isinstance(exc, ImportError) and "ezdxf" in str(exc):
                if _missing_dep_warned:
                    logger.debug("Sheet %s (%s) skipped: %s", sheet_id, stem, exc)
                else:
                    logger.warning("Sheet %s (%s) skipped: %s", sheet_id, stem, exc)
                    _missing_dep_warned = True
            else:
                logger.warning("Sheet %s (%s) failed: %s", sheet_id, stem, exc)

    if failures:
        logger.error(
            "Package incomplete: %d/%d sheets generated, %d failed",
            len(results),
            len(_SHEET_MANIFEST),
            len(failures),
        )
        raise PackageGenerationError(failures)

    logger.info("Package complete: %d/%d sheets in %s", len(results), len(_SHEET_MANIFEST), out)
    return results


__all__ = [
    "generate_package",
    "PackageGenerationError",
    "SHEET_MANIFEST",
    "SHEET_COUNT",
    "resolve_sheet",
]
