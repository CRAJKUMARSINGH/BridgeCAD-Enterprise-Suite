# Synthetic engineer suite guide

The suite runs 151 beginner, 151 intermediate and 151 advanced sessions.
Each case starts with a repository synthetic model and perturbs it with a
deterministic seed. Negative scenarios edit the serialized workbook so the
command reads exactly the workbook an engineer would submit. Generated outputs
are from the v0.1.0-rc1 class review build.

## Run and report

Install the repository Python dependencies, including openpyxl, ezdxf,
reportlab, PyYAML, Pydantic, Typer, Rich and Streamlit for the UI smoke checks.

```powershell
python scripts/synthetic_engineer_suite.py --workers 6
python scripts/synthetic_engineer_entrypoints.py <run-id>
python scripts/synthetic_engineer_plan_audit.py <run-id>
python scripts/synthetic_engineer_report.py <run-id>
```

Use the run ID printed by the suite. `--per-level 8` is a pilot and
`--run-id <run-id>` resumes an interrupted run using completed manifests.
Use a fresh run ID after changing source code, dependencies, or case inputs.

## Permanent recording convention

Use a unique `outputs/YYYY-MM-DD_HHMMSS_IST_<level>_<engineer-id-or-slug>/`
for each testing or design session. Generate the timestamp in Asia/Kolkata.
Store original submissions and invocation options in `input/`. Store
artifacts, validation records, errors, withheld sheets and the case manifest in
`output/`. Capture failed and intentionally invalid submissions as evidence.
Synthetic run data remains local and is ignored by Git.

Sheets 1–7 are the core CLI coverage measure. CLI export also attempts sheets
5A, 5B, 8 and 9 and may produce a ZIP with failed stages. Check the bundle
manifest in addition to the process result. Streamlit also exposes a separate
Phase-2 detailed set. Its sheet IDs and delivery path differ from the CLI set.

Automated QA and file integrity are evidence about the tested build. Release
and construction acceptance require approved field, design, rate, quantity and
drawing references. External AI review is omitted to honor local-only data.
