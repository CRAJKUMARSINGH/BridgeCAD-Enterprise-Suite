"""Replay representative suite workbooks through CLI and Streamlit entry points."""
from __future__ import annotations

import argparse
import traceback

from synthetic_engineer_suite import BUILD, ROOT, write_json


def replay_cli(workbook, output):
    from typer.testing import CliRunner

    from bridgecad_cli.main import app

    results = {}
    for name, args in {
        "validate": ["validate", str(workbook), "--report", str(output / "qa.html")],
        "draw": ["draw", "gad", str(workbook), "-o", str(output / "drawings")],
        "bill": ["bill", "gen", str(workbook), "-o", str(output / "bill")],
    }.items():
        result = CliRunner().invoke(app, args)
        (output / f"{name}.log").write_text(result.output, encoding="utf-8")
        results[name] = {"exit": result.exit_code, "unexpected_exception": (
            str(result.exception) if result.exception and not isinstance(result.exception, SystemExit) else None
        )}
    return results


def replay_ui(workbook, page, action, phase_two=False):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(ROOT / "apps" / "streamlit-ui" / "app.py"), default_timeout=90)
    app.run()
    app.sidebar.radio[0].set_value(next(label for label in app.sidebar.radio[0].options if page in label))
    app.run()
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    app.file_uploader[0].set_value((workbook.name, workbook.read_bytes(), mime))
    if phase_two:
        app.checkbox[0].check()
    app.run()
    selected = next((button for button in app.button if action in button.label), None)
    if selected:
        selected.click().run()
    return {
        "page": page, "action_clicked": selected is not None, "phase_two": phase_two,
        "exceptions": [element.value for element in app.exception],
        "errors": [element.value for element in app.error],
        "warnings": [element.value for element in app.warning],
        "success": [element.value for element in app.success],
        "downloads": len(app.get("download_button")),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    parser.add_argument("--recheck", action="store_true", help="Keep the baseline and save the replay separately")
    args = parser.parse_args()
    for suffix in ("beginner_BEG-001", "intermediate_INT-001", "advanced_ADV-003"):
        case = ROOT / "outputs" / f"{args.run_id}_{suffix}"
        workbook = case / "input" / "submission.xlsx"
        output = case / "output" / ("entrypoints-recheck" if args.recheck else "entrypoints")
        output.mkdir(exist_ok=True)
        result = {"build": BUILD, "cli": replay_cli(workbook, output), "streamlit": []}
        for page, action, phase_two in (
            ("Drawing Gen", "Generate GAD", False),
            ("BOQ Generator", "Generate BOQ", False),
            ("Export Bundle", "Run Full Export", False),
            ("Export Bundle", "Run Full Export", True),
        ):
            try:
                result["streamlit"].append(replay_ui(workbook, page, action, phase_two))
            except Exception:
                result["streamlit"].append({"page": page, "phase_two": phase_two,
                                            "exception": traceback.format_exc()})
        write_json(output / "results.json", result)
        print(f"{suffix}: {output / 'results.json'}", flush=True)


if __name__ == "__main__":
    main()
