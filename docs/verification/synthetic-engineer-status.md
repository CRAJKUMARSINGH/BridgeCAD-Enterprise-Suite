# Synthetic engineer suite status

## Baseline and rechecks

The v0.1.0-rc1 class baseline completed 453 independent synthetic submissions,
151 per level. All 400 accepted workbooks produced core sheets 1–7 and passed
ZIP integrity checks. All 53 rejected cases submitted a 3.25 m carriageway.
The 400 generated cases were Partial because QA, scaffold, or BOQ findings
remained. Across the BOQs, 988 of 14,036 positive lines had no rate.
Fifty-one blank carriageway widths, 52 blank hydraulic discharges, and 30
conflicting span counts proceeded through export.

The plan audit identified 378 native dimension scale discrepancies. It checked
deck length and pier-outline count against the submitted spans for every
generated plan. After the dimension correction, the saved beginner,
intermediate and advanced workbooks were replayed at 1:40, 1:150 and 1:400.
All three matched their declared scales and passed the plan audit. CLI and
Streamlit input handling and Streamlit's drawing download were also verified
with representative replays. The baseline is retained unchanged.

## Enhancement follow-up

Local and GitHub `main` matched at `4998d7d9` after fetching. The working tree
included the earlier suite changes and local artifacts.

1. **Sheets 2–7.** Sheet 5 is promoted under the repository drawing contract.
   Sheets 2–4, 5A, 5B, 6 and 7 retain scaffold status. Finish production DXF
   geometry checks by applicable bridge family and promote each sheet only
   once those checks pass. Start with Sheet 2 scale, chainage and levels.
2. **Traceable BOQ.** Replace heuristic quantities with model-backed
   take-off and expose unsupported lines as uncalculated. Reconcile units,
   schedule codes and the provenance of the exact rate applied.
3. **QA rules.** Implement the 120 active registry stubs with clause evidence,
   applicability conditions, and positive and negative fixtures. Keep
   drawing-dependent checks tied to measured drawing evidence.
4. **Uploads.** Validate workbook structure and preserve original cell
   provenance before defaults can mask missing or conflicting inputs.
5. **Regressions.** Re-run affected drawing and export tests after each
   change. The LISP and dirt-wall references remain historical references.

**Sheet 2 unit.** The shared title block clipped the compound scale label
inside its fixed-width scale cell. The production sheet now supplies a compact
horizontal and vertical scale label, and the scale cell widens when needed
within the existing title block. The view caption still carries the vertical
exaggeration. The production DXF regression compares both complete title-block
scales with the view caption. Sheet 2 remains scaffold pending geometry gates.

The pre-change drawing run recorded 454 passes, 2 skips, 5 expected failures
and 4 failures caused by the missing Matplotlib dependency. After installation,
all 7 tests in the visual module passed. The targeted post-change run passed
32 tests. The visual hash tests still emit a Pillow deprecation warning.

## Scale and workbook follow-up

- Fresh `.[dev,draw]` environment with Matplotlib 3.11.2:
  `7 passed, 4 warnings in 28.15s` for the visual module and
  `466 passed, 2 skipped, 5 xfailed, 4 warnings in 79.51s (0:01:19)`
  for the drawing suite. These results predate the workbook reconciliation change.
- Plain standalone scale captions drive the automatic dimension conversion.
  Compound, embedded and suffixed captions keep their authored labels.
  Overlong scale labels end with an ellipsis. The workbook replays at
  1:40, 1:150 and 1:400 each recorded zero plan findings.
- All 30 baseline workbooks with conflicting span counts now exit 1 through
  the CLI and produce zero ZIPs. The diagnostic names both workbook cells
  when both counts are present. Tests cover each direction of disagreement.
- The ZIP manifest and Streamlit export page show all 11 per-sheet verdicts.
  A file in the archive can carry a scaffold verdict. Missing files show
  as withheld, and all other generated sheets require review.
- Sheet 2 and the other six scaffold entries remain gated. Blank width and
  applicable hydraulic input provenance still require a strict export path.
  The 453-case baseline remains the source of the original occurrence counts.

## Strict CLI export and regression follow-up

- `bridgecad-cli export all WORKBOOK --strict-inputs` checks width and
  applicable design discharge before workbook defaults. The legacy reader
  remains available for preview. The strict CLI rejected all 51 blank-width
  and 52 blank-discharge submissions, with zero ZIPs across those 103
  selective replays. The focused reconciliation and strict-input run reported
  `4 passed in 64.90s (0:01:04)`.
- The production Sheet 2 DXF check measured the 5.3 m HFL-LWL separation and
  pier centres at 12 m and 30 m for unequal spans. Pytest reported
  1 passed in 238.73s (0:03:58). Sheet 2 retains scaffold status.
- End-to-end cell provenance still needs a persisted record, and strict
  export still needs Streamlit and API entry points.
- The post-verdict drawing run reported
  `1 failed, 466 passed, 2 skipped, 5 xfailed, 4 warnings in 775.40s (0:12:55)`.
  Sheet 1 took 4.39 s against its 4 s budget. An isolated recheck also
  exceeded the budget. Both live and fixture-backed Streamlit AppTest replays
  timed out. Bundle manifest verification passed independently.

## Rectification plan

| Priority | Finding and root cause | Concrete action | State |
| --- | --- | --- | --- |
| Blocker | The export specification declares scaffold sheets in generated packages. File integrity demonstrates that a DXF can be read while the declared content gaps still apply. | Promote each declared sheet only after its applicable geometry and required-content gates pass against approved references. Keep the existing review label and add a per-sheet release verdict to the product UI. | Open for geometry and promotion. Per-sheet review verdicts now appear in the ZIP and Streamlit. |
| Blocker | Baseline package postprocessing substituted 1:100 for automatically scaled sheets and applied one factor to mixed-scale or schematic sheets. The measured dimension annotation then disagreed with the geometry. | Use the exact single-scale title-block caption for the native conversion. Retain authored labels on mixed-scale and schematic sheets pending dimension-level scale metadata. Verify the scale on replayed plan exports. | Fixed in this run |
| Blocker | The workbook reader strips blank fields and injects a 7.50 m carriageway width and a default hydraulic discharge before rules run. The processed project no longer identifies the missing submitted values. | Preserve cell provenance and add a strict final-export path that withholds work when essential geometry or applicable hydraulics are absent. Retain legacy workbook import as an explicitly flagged preview. | Strict CLI guard verified. Full provenance and UI/API enforcement remain open. |
| High | Selection and geometry could carry conflicting span counts through workbook import. | Reject conflicting submissions at the shared workbook boundary, identify both cell references, and withhold the export. Regression tests cover both ordering directions. | Fixed for canonical workbooks. Baseline replay 30 conflicts exported → 0. |
| High | The BOQ processor requests positive quantities under item codes with no matching seeded rate. The suite observes 301.6 and 510.1 across families and foundation-dependent gaps such as 1801.7, 1810.1 and 1810.2. | Reconcile processor codes with the supported schedule by scope, unit, concrete grade and pavement thickness. Keep unmatched rows explicitly unpriced. Establish the source and date of each adopted rate. | Open |
| High | The concrete grade-to-item table in the processor disagrees with the bundled rate metadata. For example, the processor maps M30 to 1701.4 and the bundled catalogue describes that item as M35. | Use a grade-keyed catalogue mapping with exact metadata checks and an explicit unavailable-grade path. Verify estimate changes against a reviewed rate and quantity fixture. | Open |
| High | Quantity provenance includes conditional allowances and heuristics such as pile testing and well-cap quantities. Nonzero arithmetic can coexist with under-specified inputs. | Derive quantities from the corresponding detailing or expressly retain provisional classification. Check quantity and dimension units for each foundation and wearing-course item against known synthetic calculations. | Open |
| High | Rule failures and failed export stages can coexist with a ZIP and a successful process exit. The orchestration contract preserves partial artifacts. | Add an opt-in strict exit policy backed by a machine-readable release verdict. Keep partial previews downloadable with visible unmet stages and named rules. | Open |
| High | Streamlit Phase-2 export imports a module-level function where the generator exposes an instance method. The replay first fails on a stale `ezdxf.Drawing` annotation. The wrapper also builds an empty variable mapping and expects a returned ZIP even though the generator writes a directory and returns a Boolean. | Add a typed BridgeProject adapter with required-field checks, call the supported generator, then assemble and validate the seven files. Avoid silently generating defaults. | Open |
| Medium | Interactive CLI commands propagated typed input errors. Schema rejection of a 3.25 m carriageway is expected, but the CLI needed a clean diagnostic. | Catch workbook and schema validation errors in the shared CLI loader, print the diagnostic, and exit 1. | Fixed in this run |
| High | Streamlit Drawing Gen removed its temporary directory before rendering sizes, previews and the download control. | Read sizes and previews while files exist, and assemble the ZIP in memory. Replay the same valid workbook through the upload, generation and download control. | Fixed in this run |
| Medium | Streamlit displayed uncaught exceptions on BOQ and full-export pages for workbook model errors. | Handle parse and schema errors in the shared workbook loader and display the input diagnostic in the active page. | Fixed in this run |
| Medium | BOQ rate provenance hardcodes the MORTH source for most priced records. The export manifest recomputes provenance without forwarding the selected pricing state. | Track base rate, any actual schedule override, adjustment factor and selected pricing state from the same priced objects used by CSV, XLSX and PDF. | Open |
| Medium | Export help and UI text mix eight-sheet, seven-sheet and actual manifest counts. | Derive public sheet counts from the active manifest and use distinct names for the current CLI core package and the optional Phase-2 layouts. | Open |
| Medium | Automated QA includes advisory findings and source-data requests even on complete synthetic workbook submissions. The score excludes technical ERR findings by design. | Show fatal, warning, advisory and engine-error counts independently. Build controlled rule fixtures for assertions about false positives and false negatives. | Open |
| Low | Timing reflects local parallel load and host I/O. The suite lacks a release performance budget for these synthetic sessions. | Capture a repeatable serial baseline on a specified host before setting percentiles or regression thresholds. | Open |

The detailed report links each case to the exact workbook and its output
manifest. The grouped issue inventory carries rule IDs, missing rates,
provisional quantity basis, scaffolds, archive flags and exceptions. See the
[guide](synthetic-engineer-guide.md) for the permanent folder convention.
