"""Run independent, reproducible synthetic BridgeCAD engineer sessions."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import random
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(ROOT), *(str(p) for p in (ROOT / "packages").glob("bridgecad-*")),
    str(ROOT / "apps" / "cli-console"), str(ROOT / "packages" / "bridgecad-core" / "tests"),
    str(ROOT / "tests" / "integration"),
]

LEVELS = ("beginner", "intermediate", "advanced")
IST = timezone(timedelta(hours=5, minutes=30), "IST")
BUILD = "v0.1.0-rc1 class - synthetic review build"
CORE = set("1234567")


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def make_workbook(level, index, engineer, workbook):
    from fixtures_projects import (
        build_sample_culvert_8m_box, build_sample_major_3x12m, build_sample_minor_12m_valid,
    )
    from openpyxl import load_workbook
    from test_full_pipeline import _build_project

    from bridgecad_core.types import FoundationType, PierType
    from bridgecad_io import write_excel

    seed = 45300 + LEVELS.index(level) * 151 + index
    rng = random.Random(seed)
    family, builder, span_range = {
        "beginner": [
            ("solid slab", build_sample_minor_12m_valid, (6, 13)),
            ("T-beam", _build_project, (12, 20)),
        ],
        "intermediate": [
            ("solid slab", build_sample_minor_12m_valid, (7, 14)),
            ("T-beam", _build_project, (13, 23)),
            ("box culvert", build_sample_culvert_8m_box, (5, 9)),
        ],
        "advanced": [
            ("continuous PSC", build_sample_major_3x12m, (18, 28)),
            ("T-beam", _build_project, (16, 25)),
            ("continuous PSC viaduct", build_sample_major_3x12m, (23, 35)),
            ("box culvert", build_sample_culvert_8m_box, (6, 10)),
        ],
    }[level][(index - 1) % {"beginner": 2, "intermediate": 3, "advanced": 4}[level]]
    project = builder()
    count = rng.randint(*{"beginner": (1, 2), "intermediate": (2, 4), "advanced": (3, 8)}[level])
    if family == "box culvert":
        count = 1
    spans = [Decimal(rng.randint(*span_range)) + Decimal(rng.choice(["0", ".25", ".50"])) for _ in range(count)]
    skew = Decimal(rng.randint(*{"beginner": (0, 0), "intermediate": (0, 18), "advanced": (17, 48)}[level]))
    geom = project.geometry_input
    project.geometry_input = geom.model_copy(update={"span_count": count, "span_lengths_m": spans})
    geom = project.geometry_input
    project.bridge_selection.span_count = count
    geom.skew_angle_deg = skew
    geom.skew_direction = rng.choice(["LEFT", "RIGHT"]) if skew else "NONE"
    geom.carriageway_width_m = Decimal(rng.choice(["7.0", "7.5", "8.5", "10.5"] if level != "beginner" else ["7.0", "7.5"]))
    center = Decimal(rng.randrange(2000, 64000)) / 1000
    geom.chainage_start_km = center - sum(spans) / 2000
    geom.chainage_end_km = center + sum(spans) / 2000
    project.project_master.chainage_km = center
    project.project_master.project_title = f"{engineer} | {BUILD}"
    project.project_master.project_code = engineer.replace("-", "-2026-")
    project.project_master.bridge_name = f"Synthetic {family} {engineer}"
    project.substructure.pier_height_typical_m = Decimal(rng.randint(4, 14 if level == "advanced" else 7))
    if level != "beginner":
        project.substructure.pier_type = rng.choice([PierType.WALL, PierType.ROUND])
        project.substructure.abutment_type = rng.choice(["CANTILEVER", "GRAVITY"])
    foundation = str(project.bridge_selection.foundation_type)
    if level == "advanced" and family != "box culvert" and index % 3 == 0:
        project.bridge_selection.foundation_type = FoundationType.WELL
        project.foundation_details.type = FoundationType.WELL
        project.foundation_details.well_diameter_m = Decimal("7.5")
        project.foundation_details.well_steining_tmm = 1500
        project.foundation_details.well_depth_below_bed_m = Decimal("16")
        foundation = "WELL"
    write_excel(project, workbook)
    mutation = "complete"
    if level != "beginner":
        choice = index % (7 if level == "intermediate" else 5)
        if choice < 4:
            section, field, value, mutation = [
                ("geometry_input", "carriageway_width_m", None, "missing width"),
                ("geometry_input", "carriageway_width_m", 3.25, "narrow carriageway"),
                ("bridge_selection", "span_count", count + 1, "conflicting span counts"),
                ("hydraulic_data", "design_discharge_cumecs", None, "missing hydraulic discharge"),
            ][choice]
            if level == "intermediate" and choice == 2:
                section, field, value, mutation = ("geometry_input", "gradient_pct", None, "missing gradient")
            book = load_workbook(workbook)
            for sheet in book:
                if section.replace("_", "") not in "".join(c for c in sheet.title.lower() if c.isalnum()):
                    continue
                for row in sheet.iter_rows():
                    for cell in row:
                        if cell.value == field:
                            sheet.cell(cell.row, cell.column + 1).value = value
                            break
                    else:
                        continue
                    break
                else:
                    continue
                break
            else:
                book.close()
                raise ValueError(f"Workbook field not found: {section}.{field}")
            book.save(workbook)
            book.close()
    return {
        "seed": seed, "family": family, "spans_m": [str(s) for s in spans],
        "skew_deg": str(skew), "width_m_before_edit": str(geom.carriageway_width_m),
        "foundation": foundation, "mutation": mutation,
        "bridge_name": project.project_master.bridge_name,
        "project_title": project.project_master.project_title,
    }


def invoke_cli(workbook, output, state):
    from typer.testing import CliRunner

    from bridgecad_cli.main import app

    args = ["export", "all", str(workbook), "-o", str(output)]
    if state:
        args.extend(["--state", state])
    result = CliRunner().invoke(app, args, color=False)
    log = result.output
    if result.exception and result.exit_code:
        log += "".join(traceback.format_exception(result.exception))
    (output / "cli.log").write_text(log, encoding="utf-8")
    return result.exit_code


def audit_bundle(path, output):
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        entries = archive.namelist()
        expected = {
            f"{ {'dxf': 'drawings', 'bill': 'bill', 'qa': 'qa', 'bbs': 'bbs'}[category]}/{name}"
            for category, names in manifest["contents"].items() for name in names
        }
        actual = set(entries) - {"manifest.json"}
        errors = []
        if archive.testzip() is not None:
            errors.append("CRC error")
        if actual != expected or len(entries) != len(set(entries)):
            errors.append("Archive members disagree with manifest")
        for name in sorted(actual):
            disk_file = output / name
            if not disk_file.is_file() or archive.read(name) != disk_file.read_bytes():
                errors.append(f"Archive/disk mismatch: {name}")
    return {"errors": errors, "members": sorted(actual), "manifest": manifest}


def audit_drawings(output, requirements):
    import ezdxf

    from bridgecad_ai.drawing_review import extract_facts, rule_checks
    from bridgecad_draw.booklet import SHEET_MANIFEST
    from bridgecad_draw.layers import LAYER_REGISTRY

    findings = {}
    for sheet_id, _, stem, _, _ in SHEET_MANIFEST:
        path = output / "drawings" / f"submission_{stem}.dxf"
        if not path.is_file():
            continue
        try:
            doc = ezdxf.readfile(path)
            layer_names = {layer.dxf.name.casefold() for layer in doc.layers}
            entities = list(doc.modelspace())
            used = sorted({entity.dxf.layer for entity in entities})
            audit = doc.audit()
            findings[sheet_id] = {
                "file": path.name, "entities": len(entities), "layers": used,
                "undefined_layers": [layer for layer in used if layer.casefold() not in layer_names],
                "unregistered_layers": [layer for layer in used if layer.upper() not in LAYER_REGISTRY],
                "audit_errors": [str(error.message) for error in audit.errors],
                "audit_fixes": [str(fix.message) for fix in audit.fixes],
            }
            if requirements and sheet_id == "1":
                findings[sheet_id]["review"] = [
                    asdict(item) for item in rule_checks(extract_facts(path), requirements)
                ]
        except Exception:
            findings[sheet_id] = {"file": path.name, "error": traceback.format_exc()}
    return findings


def audit_boq(output, project, state):
    from bridgecad_bill.processor import build_boq, extract_and_price

    path = output / "bill" / "submission_BOQ.csv"
    if not path.is_file():
        return None
    boq = extract_and_price(project, state=state)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for _ in range(4):
            next(stream)
        rows = list(csv.DictReader(stream))
    lines = [r for r in rows if r["Item Code"]]
    positive = [r for r in lines if Decimal(r["Quantity"]) > 0]
    amounts = [
        r["Item Code"] for r in positive if r["Rate (INR)"] and (
            not r["Amount (INR)"] or abs(
                Decimal(r["Quantity"]) * Decimal(r["Rate (INR)"]) - Decimal(r["Amount (INR)"])
            ) > Decimal("0.02")
        )
    ]
    return {
        "state": state, "lines": len(lines), "positive_lines": len(positive),
        "unpriced": [r["Item Code"] for r in positive if not r["Rate (INR)"]],
        "amount_discrepancies": amounts, "statuses": sorted({r["Status"] for r in lines}),
        "grand_total_inr": str(boq.grand_total),
        "provenance": [asdict(line) for line in build_boq(project, state=state)],
    }


def run_case(task):
    from pydantic import ValidationError

    from bridgecad_core.validation import run_all
    from bridgecad_io import read_excel
    from bridgecad_io.exceptions import ExcelParseError

    run_id, level, index = task
    engineer = f"{level[:3].upper()}-{index:03d}"
    case = ROOT / "outputs" / f"{run_id}_{level}_{engineer}"
    inputs = case / "input"
    output = case / "output"
    inputs.mkdir(parents=True, exist_ok=True)
    write_json(inputs / "session.json", {"id": engineer, "level": level, "build": BUILD})
    output.mkdir(exist_ok=True)
    manifest_path = output / "manifest.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    started = time.perf_counter()
    workbook = inputs / "submission.xlsx"
    state = (None, "MH", "KA", "UP")[index % 4]
    record = {"id": engineer, "level": level, "build": BUILD, "folder": case.name, "flags": []}
    flags = record["flags"]
    log = logging.FileHandler(output / "pipeline.log", mode="w", encoding="utf-8")
    root_logger = logging.getLogger()
    root_logger.addHandler(log)
    original_log_level = root_logger.level
    root_logger.setLevel(logging.INFO)
    try:
        record["request"] = make_workbook(level, index, engineer, workbook)
        write_json(inputs / "request.json", record | {
            "state_override": state, "workbook_sha256": hashlib.sha256(workbook.read_bytes()).hexdigest(),
            "deliverables": ["sheets 1-7", "priced BOQ", "QA", "ZIP"],
            "drawing_review": level == "advanced",
        })
        record["cli_exit"] = invoke_cli(workbook, output, state)
        if record["cli_exit"]:
            flags.append("CLI returned a nonzero exit")
        try:
            project = read_excel(workbook)
            qa = run_all(project)
            failed = [asdict(f) for f in qa.failed_findings()]
            record["qa"] = {
                "score": qa.score, "critical": qa.critical_fail_count, "failed_rules": failed,
                "checks": len(qa.findings),
            }
            write_json(output / "validation.json", {
                "build": BUILD, "score": qa.score, "findings": [asdict(f) for f in qa.findings],
            })
            if failed:
                flags.append("Project QA flagged input")
            record["resolved_input"] = {
                "width_m": str(project.geometry_input.carriageway_width_m),
                "selection_span_count": project.bridge_selection.span_count,
                "geometry_span_count": project.geometry_input.span_count,
                "hydraulic_discharge": str(project.hydraulic_data.design_discharge_cumecs),
            }
        except ExcelParseError as exc:
            flags.append("Workbook rejected by input reconciliation")
            record["schema_errors"] = [{"loc": [exc.field or "workbook"], "msg": exc.message}]
            write_json(output / "validation.json", {"build": BUILD, "schema_errors": record["schema_errors"]})
        except ValidationError as exc:
            flags.append("Workbook rejected by schema validation")
            record["schema_errors"] = exc.errors(include_url=False)
            write_json(output / "validation.json", {"build": BUILD, "schema_errors": record["schema_errors"]})
        except Exception:
            flags.append("Input validation raised an exception")
            (output / "validation-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        if "qa" in record:
            try:
                record["boq"] = audit_boq(output, project, state)
            except Exception:
                flags.append("BOQ inspection raised an exception")
                (output / "boq-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        requirements = {key: record["request"][key] for key in ("bridge_name", "project_title")}
        record["drawings"] = audit_drawings(output, requirements if level == "advanced" else {})
        good = {
            sheet for sheet, audit in record["drawings"].items()
            if audit.get("entities") and not (audit.get("error") or audit.get("audit_errors"))
        }
        record["core_sheets"] = sorted(good & CORE)
        record["missing_core"] = sorted(CORE - good)
        if record["missing_core"]:
            flags.append("Requested core sheets missing or invalid")
        if any(a.get("undefined_layers") or a.get("unregistered_layers") or a.get("audit_fixes") or a.get("audit_errors") for a in record["drawings"].values()):
            flags.append("DXF layer or audit fixes")
        if any(i["status"] != "pass" for a in record["drawings"].values() for i in a.get("review", [])):
            flags.append("Drawing review flagged plan")
        path = output / "submission_bundle.zip"
        if path.exists():
            record["bundle"] = audit_bundle(path, output)
            meta = record["bundle"]["manifest"]
            if record["bundle"]["errors"] or meta.get("failed_stages") or meta.get("manifest_error"):
                flags.append("Export integrity or stage failure")
            if meta.get("scaffold_sheets"):
                flags.append("Prototype scaffold sheets declared")
        else:
            flags.append("Export bundle missing")
        boq = record.get("boq")
        if not boq or not boq["positive_lines"] or boq["unpriced"] or boq["amount_discrepancies"]:
            flags.append("BOQ absent, incomplete or arithmetically inconsistent")
        if boq and any(s in boq["statuses"] for s in ("estimated", "not_calculated")):
            flags.append("BOQ includes provisional quantities")
        if record["request"]["mutation"] == "missing width" and record.get("qa") is not None and not record["cli_exit"]:
            flags.append("Missing mandatory submission value proceeded without a critical finding")
    except Exception:
        flags.append("Session raised an exception")
        (output / "session-error.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        root_logger.setLevel(original_log_level)
        root_logger.removeHandler(log)
        log.close()
    record["seconds"] = round(time.perf_counter() - started, 3)
    record["status"] = "Fail" if not record.get("core_sheets") else "Partial" if flags else "Pass"
    temporary_manifest = manifest_path.with_suffix(".tmp")
    write_json(temporary_manifest, record)
    temporary_manifest.replace(manifest_path)
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-level", type=int, choices=range(1, 152), default=151, metavar="1..151")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--run-id", default=datetime.now(IST).strftime("%Y-%m-%d_%H%M%S_IST"))
    args = parser.parse_args()
    if datetime.strptime(args.run_id, "%Y-%m-%d_%H%M%S_IST").strftime("%Y-%m-%d_%H%M%S_IST") != args.run_id:
        parser.error("run ID must be YYYY-MM-DD_HHMMSS_IST")
    import ezdxf, openpyxl, pydantic, reportlab, typer  # dependency preflight

    tasks = [(args.run_id, level, index) for index in range(1, args.per_level + 1) for level in LEVELS]
    print(f"Run {args.run_id}: {len(tasks)} sessions", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for count, record in enumerate(pool.map(run_case, tasks), 1):
            print(f"{count}/{len(tasks)} {record['id']}: {record['status']} | {', '.join(record['flags'])}", flush=True)


if __name__ == "__main__":
    main()
