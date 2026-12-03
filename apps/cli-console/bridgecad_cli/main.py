"""
BridgeCAD Enterprise — CLI console (M7).

Real commands:
  bridgecad draw gad   <input.xlsx> -o <outdir>   → 8-sheet DXF package
  bridgecad validate   <input.xlsx>               → QA compliance check
  bridgecad bill gen   <input.xlsx> -o <outdir>   → Excel + CSV BOQ
  bridgecad export all <input.xlsx> -o <outdir>   → full ZIP bundle
  bridgecad plugin list / info <id>
  bridgecad template new <type> -o <out.xlsx>
  bridgecad version / health
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

# ── sys.path bootstrapping (dev install without pip editable) ─────────────
_SUITE = Path(__file__).parents[3]
for _pkg in [
    "bridgecad-core",
    "bridgecad-io",
    "bridgecad-draw",
    "bridgecad-bill",
    "bridgecad-qa",
    "bridgecad-export",
    "bridgecad-plugins",
]:
    _p = _SUITE / "packages" / _pkg
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

__version__ = "0.1.0-rc1"
__codename__ = "BRIDGECAD-OSS-1.0"

logging.basicConfig(level=logging.WARNING)

console = Console()
app = typer.Typer(
    name="bridgecad",
    help="🌉 BridgeCAD Enterprise Suite — AI-powered bridge GAD generator.",
    rich_markup_mode="rich",
    no_args_is_help=True,
)

# Sub-app groups
draw_app = typer.Typer(help="DXF drawing generation.", no_args_is_help=True)
bill_app = typer.Typer(help="Bill of Quantities.", no_args_is_help=True)
export_app = typer.Typer(help="Unified export → ZIP bundle.", no_args_is_help=True)
plugin_app = typer.Typer(help="Plugin management.", no_args_is_help=True)
template_app = typer.Typer(help="Excel template operations.", no_args_is_help=True)

app.add_typer(draw_app, name="draw")
app.add_typer(bill_app, name="bill")
app.add_typer(export_app, name="export")
app.add_typer(plugin_app, name="plugin")
app.add_typer(template_app, name="template")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_project(xlsx: Path, *, strict: bool = False):
    """Load an Excel workbook into a BridgeProject."""
    from pydantic import ValidationError
    from rich.text import Text

    from bridgecad_io.excel_reader import read_excel
    from bridgecad_io.exceptions import ExcelParseError

    try:
        return read_excel(xlsx, strict=strict)
    except (ExcelParseError, ValidationError) as exc:
        console.print(Text(f"Invalid workbook: {exc}", style="red"))
        raise typer.Exit(1) from exc


def _resolve_output(output: Path | None, _suffix: str) -> Path:
    p = output or Path.cwd() / "output"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------
# Root commands
# ---------------------------------------------------------------------------


@app.command("version")
def version_cmd(_verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    """Show BridgeCAD version."""
    console.print(
        Panel(
            f"[bold cyan]{__codename__}[/]  [green]v{__version__}[/]\n"
            "[dim]Python ≥ 3.11  |  ezdxf ≥ 1.4  |  Pydantic V2[/]",
            title="🌉 BridgeCAD Enterprise Suite",
            expand=False,
        )
    )


@app.command("health")
def health_cmd() -> None:
    """Run health probes on all packages."""
    checks = []
    pkgs = {
        "bridgecad_core": "types, models, geometry, validation",
        "bridgecad_io": "excel_reader, excel_template",
        "bridgecad_draw": "7 drawing sheets + booklet",
        "bridgecad_bill": "rates_db, processor, formatters",
        "bridgecad_qa": "rules_engine, compliance, reports",
        "bridgecad_export": "orchestrator, bundler",
        "bridgecad_plugins": "registry (3 built-in plugins)",
    }
    for pkg, desc in pkgs.items():
        try:
            __import__(pkg)
            checks.append((pkg, "✅ OK", desc))
        except Exception as e:
            checks.append((pkg, f"❌ {e}", desc))

    t = Table(title="Package Health", show_lines=False)
    t.add_column("Package", style="cyan", min_width=22)
    t.add_column("Status", min_width=8)
    t.add_column("Provides", style="dim")
    for pkg, status, desc in checks:
        t.add_row(pkg, status, desc)
    console.print(t)


@app.command("validate")
def validate_cmd(
    input_file: Path = typer.Argument(..., help="Path to BridgeCAD Excel workbook"),
    report_html: Path | None = typer.Option(
        None, "--report", "-r", help="Save HTML QA report here"
    ),
) -> None:
    """Validate an Excel workbook against all 30 IRC/MORTH checks."""
    if not input_file.exists():
        console.print(f"[red]File not found: {input_file}[/]")
        raise typer.Exit(1)
    with console.status("Loading workbook …"):
        project = _load_project(input_file)
    with console.status("Running 30 QA checks …"):
        from bridgecad_core.validation import run_all
        from bridgecad_qa.compliance import score as _score

        report = run_all(project)
        comp = _score(report)

    colour = (
        "green" if comp.grade in ("A+", "A") else "yellow" if comp.grade in ("B", "C") else "red"
    )
    console.print(
        Panel(
            f"[bold {colour}]Score: {comp.overall}/100  Grade: {comp.grade}[/]\n"
            f"Critical fails: {comp.critical_fails}  |  "
            f"Warning fails: {comp.warning_fails}  |  "
            f"Total checks: {len(report.findings)}",
            title="🔍 QA Compliance Result",
        )
    )

    # Show failures
    fails = report.failed_findings()
    if fails:
        t = Table(title="Failed Checks", show_lines=False)
        t.add_column("ID", style="red", width=6)
        t.add_column("Sev", width=10)
        t.add_column("Message")
        for f in fails:
            t.add_row(
                f.check_id,
                f.severity.name if hasattr(f.severity, "name") else str(f.severity),
                f.message,
            )
        console.print(t)

    if report_html:
        from bridgecad_qa.reports import generate_html_report

        generate_html_report(report, report_html, project)
        console.print(f"[green]HTML report saved:[/] {report_html}")

    raise typer.Exit(0 if comp.critical_fails == 0 else 1)


@app.command("calc-sheet")
def calc_sheet_cmd(
    input_file: Path | None = typer.Argument(None, help="BridgeCAD Excel workbook"),
    demo: bool = typer.Option(False, "--demo", help="Use the bundled demo project"),
    output: Path | None = typer.Option(None, "-o", "--output", help="Write markdown here"),
) -> None:
    """Render a clause-mapped calculation sheet (markdown) for a project."""
    from bridgecad_cli.calc_sheet import main as _main

    argv: list[str] = ["--demo"] if demo or input_file is None else [str(input_file)]
    if output is not None:
        argv += ["-o", str(output)]
    raise typer.Exit(_main(argv))


# ---------------------------------------------------------------------------
# draw sub-commands
# ---------------------------------------------------------------------------


@draw_app.command("gad")
def draw_gad_cmd(
    input_file: Path = typer.Argument(..., help="BridgeCAD Excel workbook"),
    output_dir: Path = typer.Option(Path("./output/drawings"), "-o", "--output"),
    scale: int | None = typer.Option(
        None, "-s", "--scale", help="Plot scale denominator (omit for standard per-sheet scales)"
    ),
    prefix: str = typer.Option("GAD", "-p", "--prefix"),
) -> None:
    """Generate the full GAD DXF package (one sheet per manifest row)."""
    if not input_file.exists():
        console.print(f"[red]Not found: {input_file}[/]")
        raise typer.Exit(1)
    from bridgecad_draw.booklet import SHEET_COUNT

    with console.status("Loading workbook …"):
        project = _load_project(input_file)
    with console.status(f"Generating {SHEET_COUNT}-sheet DXF package → {output_dir} …"):
        from bridgecad_draw.booklet import PackageGenerationError, generate_package

        try:
            sheets = generate_package(project, output_dir, prefix=prefix, scale_denom=scale)
        except PackageGenerationError as exc:
            console.print(f"[red]Drawing package incomplete:[/] {exc}")
            raise typer.Exit(1) from exc

    expected = SHEET_COUNT
    t = Table(title=f"📐 DXF Package — {len(sheets)}/{expected} sheets")
    t.add_column("Sheet", style="cyan")
    t.add_column("Size", justify="right")
    for p in sheets:
        t.add_row(p.name, f"{p.stat().st_size//1024} KB")
    console.print(t)
    console.print(f"[green]Done.[/] Total: " f"{sum(p.stat().st_size for p in sheets)//1024} KB")


@draw_app.command("booklet")
def draw_booklet_cmd(
    input_file: Path = typer.Argument(..., help="BridgeCAD Excel workbook"),
    output_dir: Path = typer.Option(Path("./output/drawings"), "-o", "--output"),
    scale: int | None = typer.Option(None, "-s", "--scale"),
    prefix: str = typer.Option("GAD", "-p", "--prefix"),
) -> None:
    """Generate the full GAD booklet (alias of `draw gad`, documented form)."""
    draw_gad_cmd(input_file, output_dir, scale, prefix)


@draw_app.command("redline")
def draw_redline_cmd(
    input_file: Path = typer.Argument(..., help="BridgeCAD Excel workbook (title block)"),
    old_dir: Path = typer.Option(..., "--old", help="Previous rendered DXF package folder"),
    new_dir: Path = typer.Option(..., "--new", help="Current rendered DXF package folder"),
    output: Path = typer.Option(Path("./output/redline"), "-o", "--output"),
    tag: str = typer.Option("R1", "--tag", "-t", help="Revision tag for the redline"),
) -> None:
    """Diff two rendered DXF packages and emit an entity-level redline DXF."""
    if not input_file.exists():
        console.print(f"[red]Not found: {input_file}[/]")
        raise typer.Exit(1)
    import ezdxf

    from bridgecad_draw.diff import diff_sheets
    from bridgecad_draw.fingerprint import sheet_signatures
    from bridgecad_draw.sheet_revision import render_redline

    project = _load_project(input_file)
    output.mkdir(parents=True, exist_ok=True)
    changes = []
    for i, nf in enumerate(sorted(new_dir.glob("*.dxf")), start=1):
        new_sigs = sheet_signatures(ezdxf.readfile(nf).modelspace())
        of = old_dir / nf.name
        old_sigs = sheet_signatures(ezdxf.readfile(of).modelspace()) if of.exists() else {}
        changes.extend(diff_sheets(old_sigs, new_sigs, sheet_no=i))
    if not changes:
        console.print("[green]No entity changes between the two packages.[/]")
        raise typer.Exit(0)
    out = render_redline(project, output / f"redline_{tag}.dxf", changes, revision_tag=tag)
    console.print(f"[green]Redline DXF:[/] {out}  ({len(changes)} change(s))")


# ---------------------------------------------------------------------------
# bill sub-commands
# ---------------------------------------------------------------------------


@bill_app.command("gen")
def bill_gen_cmd(
    input_file: Path = typer.Argument(..., help="BridgeCAD Excel workbook"),
    output_dir: Path = typer.Option(Path("./output/bill"), "-o", "--output"),
    fmt: str = typer.Option("all", "--format", "-f", help="all | excel | csv"),
    state: str | None = typer.Option(
        None, "--state", "-S", help="State code for PWD rates (e.g. MH)"
    ),
) -> None:
    """Extract quantities and generate priced Bill of Quantities."""
    if not input_file.exists():
        console.print(f"[red]Not found: {input_file}[/]")
        raise typer.Exit(1)
    output_dir.mkdir(parents=True, exist_ok=True)
    with console.status("Loading workbook …"):
        project = _load_project(input_file)
    with console.status("Extracting quantities and pricing …"):
        from bridgecad_bill.formatters.csv_formatter import format_csv
        from bridgecad_bill.formatters.excel_formatter import format_excel
        from bridgecad_bill.processor import extract_and_price

        boq = extract_and_price(project, state=state)

    stem = input_file.stem
    saved = []
    if fmt in ("all", "excel"):
        p = format_excel(boq, output_dir / f"{stem}_BOQ.xlsx")
        saved.append(p)
    if fmt in ("all", "csv"):
        p = format_csv(boq, output_dir / f"{stem}_BOQ.csv")
        saved.append(p)

    console.print(
        Panel(
            f"Grand Total: [bold green]INR {float(boq.grand_total):,.0f}[/]\n"
            f"Sub-total: INR {float(boq.subtotal):,.0f}\n"
            f"Contingency ({boq.contingency_pct}%): INR {float(boq.contingency_amount):,.0f}",
            title="💰 BOQ Summary",
        )
    )
    for p in saved:
        console.print(f"  [cyan]{p}[/]")


# ---------------------------------------------------------------------------
# export sub-commands
# ---------------------------------------------------------------------------


@export_app.command("all")
def export_all_cmd(
    input_file: Path = typer.Argument(..., help="BridgeCAD Excel workbook"),
    output_dir: Path = typer.Option(Path("./output"), "-o", "--output"),
    state: str | None = typer.Option(None, "--state", "-S"),
    scale: int | None = typer.Option(
        None, "--scale", "-s", help="Plot scale denominator (omit for standard per-sheet scales)"
    ),
    strict_inputs: bool = typer.Option(False, "--strict-inputs", help="Require submitted width and applicable design discharge"),
) -> None:
    """Full export: DXF package + BOQ + QA HTML → ZIP bundle."""
    if not input_file.exists():
        console.print(f"[red]Not found: {input_file}[/]")
        raise typer.Exit(1)
    with console.status("Loading workbook …"):
        project = _load_project(input_file, strict=strict_inputs)
    with console.status("Running full export pipeline …"):
        from bridgecad_export.orchestrator import export_all

        bundle = export_all(
            project, output_dir, prefix=input_file.stem, state=state, scale_denom=scale
        )
    size_kb = bundle.stat().st_size // 1024
    console.print(
        Panel(
            f"[bold green]{bundle.name}[/]  ({size_kb} KB)\n"
            f"Contents: DXF drawings + BOQ Excel/CSV + QA HTML report",
            title="📦 Export Bundle Complete",
        )
    )


# ---------------------------------------------------------------------------
# plugin sub-commands
# ---------------------------------------------------------------------------


@plugin_app.command("list")
def plugin_list_cmd() -> None:
    """List all installed/available plugins."""
    from bridgecad_plugins.registry import get_registry

    reg = get_registry()
    t = Table(title=f"Installed Plugins ({len(reg)} total)")
    t.add_column("ID", style="cyan")
    t.add_column("Name")
    t.add_column("Version", justify="center")
    t.add_column("Span range", justify="center")
    t.add_column("Bridge types")
    for p in reg.all():
        t.add_row(
            p.plugin_id,
            p.name,
            p.version,
            f"{p.span_range_m[0]}–{p.span_range_m[1]} m",
            ", ".join(p.bridge_types),
        )
    console.print(t)


@plugin_app.command("info")
def plugin_info_cmd(
    plugin_id: str = typer.Argument(..., help="Plugin ID to inspect"),
) -> None:
    """Show full details for a plugin."""
    from bridgecad_plugins.registry import get_registry
    from bridgecad_plugins.runner import PluginRunner

    reg = get_registry()
    m = reg.get(plugin_id)
    if not m:
        console.print(f"[red]Plugin not found: {plugin_id}[/]")
        raise typer.Exit(1)
    runner = PluginRunner(m)
    console.print(Panel(runner.describe(), title=f"🔌 {m.name}  [{m.plugin_id} v{m.version}]"))


# ---------------------------------------------------------------------------
# template sub-commands
# ---------------------------------------------------------------------------


@template_app.command("new")
def template_new_cmd(
    bridge_type_arg: str = typer.Argument(
        None, help="Bridge type key (positional)", show_default=False
    ),
    output: Path = typer.Option(Path("template.xlsx"), "-o", "--output"),
    bridge_type_opt: str = typer.Option(
        None, "--type", "-t", help="Bridge type key (README form: --type simple_12m)"
    ),
) -> None:
    """Generate a blank 14-sheet BridgeCAD Excel template.

    Accepts the bridge type either positionally (`template new simple_12m`) or
    as `--type simple_12m`, because the README and GUIDE document the latter.
    """
    bridge_type = bridge_type_opt or bridge_type_arg or "simple_12m"
    with console.status(f"Generating template for type '{bridge_type}' …"):
        from bridgecad_io.excel_template import generate_template

        p = generate_template(output)
    console.print(f"[green]Template saved:[/] {p}  ({p.stat().st_size//1024} KB)")


@template_app.command("fill")
def template_fill_cmd(
    input_file: Path = typer.Argument(..., help="Existing BridgeCAD .xlsx to read"),
    output: Path = typer.Option(None, "-o", "--output"),
) -> None:
    """Round-trip: read Excel → BridgeProject → write back as styled template."""
    if not input_file.exists():
        console.print(f"[red]Not found: {input_file}[/]")
        raise typer.Exit(1)
    out = output or input_file.parent / f"{input_file.stem}_styled.xlsx"
    with console.status("Loading …"):
        project = _load_project(input_file)
    with console.status("Writing styled template …"):
        from bridgecad_io.excel_template import generate_template

        generate_template(out, project=project)
    console.print(f"[green]Styled template:[/] {out}")


@app.command("issue")
def issue_cmd(
    input_file: Path = typer.Argument(..., help="Path to BridgeCAD Excel workbook"),
    tag: str = typer.Option(..., "--tag", "-t", help="Revision tag, e.g. R1"),
    author: str = typer.Option("", "--author", "-a", help="Issuing engineer"),
) -> None:
    """Freeze the current project state under a revision tag (immutable)."""
    if not input_file.exists():
        console.print(f"[red]Not found: {input_file}[/]")
        raise typer.Exit(1)
    project = _load_project(input_file)
    from bridgecad_core import revisions

    try:
        rec = revisions.freeze(project, tag, author=author)
    except revisions.RevisionError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc
    console.print(f"[green]Issued {rec.tag}[/] at {rec.issued_at} by {rec.author or '—'}")


@app.command("diff")
def diff_cmd(
    input_file: Path = typer.Argument(..., help="Path to BridgeCAD Excel workbook"),
    from_tag: str = typer.Option("R1", "--from", help="Baseline revision tag"),
    to_tag: str = typer.Option(
        None, "--to", help="Compare against issued tag (default: live state)"
    ),
    output: Path = typer.Option(Path("./output/diff"), "-o", "--output"),
) -> None:
    """Diff the live project against an issued revision; write CSV + redline DXF."""
    if not input_file.exists():
        console.print(f"[red]Not found: {input_file}[/]")
        raise typer.Exit(1)
    import csv as _csv

    project = _load_project(input_file)
    from bridgecad_core import revisions

    last = revisions.last_issued(project)
    if last is None:
        console.print("[yellow]No issued revision found — nothing to diff against.[/]")
        raise typer.Exit(0)
    changes = revisions.compare_to_issued(project)
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / f"diff_{from_tag}_to_live.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = _csv.writer(fh)
        w.writerow(["sheet", "entity_key", "change"])
        for c in changes:
            w.writerow([c.split(":", 1)[0], c.split(":", 1)[-1], "CHANGED"])
    console.print(f"[green]Diff CSV:[/] {csv_path}  ({len(changes)} change(s) vs {last.tag})")
    if to_tag:
        console.print(
            "[dim]Entity-level redline: run `bridgecad draw redline "
            "--old <prev-dxf> --new <curr-dxf>` to render the redline sheet.[/]"
        )


def _entry() -> None:
    app()


if __name__ == "__main__":
    _entry()
