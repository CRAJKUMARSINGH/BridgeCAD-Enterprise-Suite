"""Build the review and issue inventory from the saved engineer manifests."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from synthetic_engineer_suite import BUILD, LEVELS, ROOT


def issue_details(record):
    for flag in record["flags"]:
        yield "Session", flag
    for error in record.get("schema_errors", []):
        yield "Schema rejection", f"{error['loc']}: {error['msg']} (submitted {error.get('input')})"
    req = record.get("request", {})
    resolved = record.get("resolved_input", {})
    if req.get("mutation") == "missing width" and resolved:
        yield "Input defaults", f"Blank width resolved to {resolved['width_m']} m"
    if req.get("mutation") == "missing hydraulic discharge" and resolved:
        yield "Input defaults", f"Blank discharge resolved to {resolved['hydraulic_discharge']} cumecs"
    if resolved and resolved["selection_span_count"] != resolved["geometry_span_count"]:
        yield "Cross-field consistency", (
            f"Selection count {resolved['selection_span_count']} disagrees with "
            f"geometry count {resolved['geometry_span_count']}; CLI exit {record['cli_exit']}"
        )
    for finding in (record.get("qa") or {}).get("failed_rules", []):
        yield "Validation", f"{finding['check_id']} [{finding['severity']}] {finding['message']}"
    for sheet, audit in record.get("drawings", {}).items():
        for key in ("undefined_layers", "unregistered_layers", "audit_errors", "audit_fixes"):
            for item in audit.get(key, []):
                yield "DXF", f"Sheet {sheet}, {key}: {item}"
        if audit.get("error"):
            yield "DXF", f"Sheet {sheet}: {audit['error']}"
        for item in audit.get("review", []):
            if item["status"] != "pass":
                yield "Drawing review", f"Sheet {sheet}, {item['id']}: {item['detail']}"
    bundle = record.get("bundle", {})
    for error in bundle.get("errors", []):
        yield "ZIP integrity", error
    meta = bundle.get("manifest", {})
    if meta.get("manifest_error"):
        yield "Export", meta["manifest_error"]
    for stage, message in meta.get("failed_stages", {}).items():
        yield "Export", f"{stage}: {message}"
    for item in meta.get("scaffold_sheets", []):
        yield "Scaffolds", item
    boq = record.get("boq") or {}
    for item in boq.get("unpriced", []):
        yield "BOQ rates", f"Positive quantity without rate: {item}"
    for item in boq.get("amount_discrepancies", []):
        yield "BOQ arithmetic", f"Line variance above INR 0.02: {item}"
    for item in boq.get("provenance", []):
        if item["status"] != "calculated":
            yield "BOQ quantity basis", (
                f"{item['item_no']} {item['description']}: {item['status']} - "
                f"{item['reason'] or item['multiplier_source']}"
            )
    folder = ROOT / "outputs" / record["folder"] / "output"
    for file in ("session-error.log", "validation-error.log", "boq-error.log"):
        if (folder / file).exists():
            trace = (folder / file).read_text(encoding="utf-8")
            lines = [line.strip() for line in trace.splitlines() if line.strip()]
            yield "Exceptions", "\n".join(lines[-12:])
    plan_path = folder / "plan-geometry-audit.json"
    if plan_path.is_file():
        for detail in json.loads(plan_path.read_text(encoding="utf-8")).get("findings", []):
            yield "Plan geometry and dimensions", detail
    for replay in ("entrypoints", "entrypoints-recheck"):
        path = folder / replay / "results.json"
        if not path.is_file():
            continue
        evidence = json.loads(path.read_text(encoding="utf-8"))
        for command, result in evidence["cli"].items():
            if result["unexpected_exception"]:
                yield "CLI replay", f"{replay} {command}: {result['unexpected_exception']}"
        for result in evidence["streamlit"]:
            for key in ("warnings", "exceptions", "errors"):
                for message in result.get(key, []):
                    yield "Streamlit", f"{replay} {result['page']}, {key}: {message}"
            if result.get("exception"):
                yield "Streamlit", f"{replay} {result['page']}: {result['exception']}"
    if record.get("cli_exit"):
        lines = (folder / "cli.log").read_text(encoding="utf-8").splitlines()
        yield "CLI", "\n".join(lines[-12:])


def priced(boq):
    return bool(boq and boq["positive_lines"] and not boq["unpriced"] and not boq["amount_discrepancies"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    args = parser.parse_args()
    out = ROOT / "outputs"
    files = sorted(out.glob(f"{args.run_id}_*/output/manifest.json"))
    records = [json.loads(file.read_text(encoding="utf-8")) for file in files]
    if not records:
        parser.error("No session manifests found")
    records.sort(key=lambda r: (LEVELS.index(r["level"]), r["id"]))
    report = out / f"{args.run_id}_suite-report"
    report.mkdir(exist_ok=True)
    stats = {}
    plans = {}
    for r in records:
        audit = out / r["folder"] / "output" / "plan-geometry-audit.json"
        if audit.is_file():
            plans[r["id"]] = json.loads(audit.read_text(encoding="utf-8"))
    issues = defaultdict(list)
    by_cluster = defaultdict(list)
    for r in records:
        req = r.get("request", {})
        by_cluster[(r["level"], req.get("family", "unavailable"), req.get("mutation", "unavailable"))].append(r)
        for category, detail in issue_details(r):
            issues[category].append((r["id"], detail))
    with (report / "per-engineer.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Engineer ID", "Level", "Requested type", "Spans (m)", "Skew (deg)",
                         "Foundation", "Input edit", "Delivered core sheets", "All DXFs on disk",
                         "BOQ rate/math check", "QA score", "Bundle present", "Status", "Key gaps", "Plan audit findings", "Case folder"])
        for r in records:
            req = r.get("request", {})
            writer.writerow([r["id"], r["level"], req.get("family"),
                             " + ".join(req.get("spans_m", [])), req.get("skew_deg"), req.get("foundation"),
                             req.get("mutation"), " ".join(r.get("core_sheets", [])),
                             " ".join(r.get("drawings", {})), priced(r.get("boq")),
                             (r.get("qa") or {}).get("score"), bool(r.get("bundle")),
                             r["status"], "; ".join(r["flags"]), "; ".join(plans.get(r["id"], {}).get("findings", [])), r["folder"]])
    for level in (*LEVELS, "all"):
        group = [r for r in records if r["level"] == level or level == "all"]
        if not group:
            continue
        stats[level] = {
            "cases": len(group), "status": dict(Counter(r["status"] for r in group)),
            "all_core_sheets": sum(len(r.get("core_sheets", [])) == 7 for r in group),
            "average_core_sheets": round(mean(len(r.get("core_sheets", [])) for r in group), 3),
            "average_dxf_files": round(mean(len(r.get("drawings", {})) for r in group), 3),
            "boq_pricing_success": sum(priced(r.get("boq")) for r in group),
            "boq_artifacts_exported": sum(r.get("boq") is not None for r in group),
            "boq_positive_lines": sum((r.get("boq") or {}).get("positive_lines", 0) for r in group),
            "boq_unpriced_positive_lines": sum(len((r.get("boq") or {}).get("unpriced", [])) for r in group),
            "boq_amount_discrepancies": sum(len((r.get("boq") or {}).get("amount_discrepancies", [])) for r in group),
            "qa_critical_cases": sum((r.get("qa") or {}).get("critical", 0) > 0 for r in group),
            "qa_rule_counts": dict(Counter(
                f["check_id"] for r in group for f in (r.get("qa") or {}).get("failed_rules", [])
            ).most_common()),
            "plans_audited": sum(bool(plans.get(r["id"], {}).get("plan")) for r in group),
            "plans_with_findings": sum(bool(plans.get(r["id"], {}).get("findings")) for r in group),
            "qa_scores": dict(Counter(str((r.get("qa") or {}).get("score", "unavailable")) for r in group)),
            "zip_integrity_pass": sum(bool(r.get("bundle") and not r["bundle"]["errors"]) for r in group),
            "average_seconds": round(mean(r["seconds"] for r in group), 3),
            "max_seconds": max(r["seconds"] for r in group),
            "slowest_cases": [{"id": r["id"], "seconds": r["seconds"]} for r in
                              sorted(group, key=lambda r: r["seconds"], reverse=True)[:5]],
            "flags": dict(Counter(flag for r in group for flag in r["flags"]).most_common()),
        }
    (report / "statistics.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    with (report / "difficulties-and-bugs.md").open("w", encoding="utf-8") as stream:
        print(f"# Difficulties and bugs\n\n{BUILD}. {len(records)} session manifests. "
              "Counts include expected validation outcomes and observed defects.\n", file=stream)
        for category, rows in sorted(issues.items()):
            print(f"## {category} ({len(rows)} observations)\n", file=stream)
            groups = defaultdict(list)
            for engineer, detail in rows:
                groups[detail].append(engineer)
            for detail, engineers in sorted(groups.items()):
                print(f"- **{', '.join(dict.fromkeys(engineers))}** â€” {detail.replace(chr(10), ' / ')}", file=stream)
            print(file=stream)
    with (report / "detailed-report.md").open("w", encoding="utf-8") as stream:
        print(f"# Synthetic engineer testing report\n\n{BUILD}. The primary workbook entry point "
              "was the CLI export command. Core sheet coverage uses sheets 1â€“7. The current manifest "
              "also requests 5A, 5B, 8 and 9. Every workbook and its SHA-256, options, log, sheet list, "
              "validation rule results, rate provenance and ZIP inventory are available through the case links.\n"
              "Pass requires a complete audited core set and no recorded flags. Partial means at least one "
              "usable core sheet and one or more flags. Fail means no usable core sheet. Deliberately invalid "
              "submissions may correctly fail. Pricing success counts positive lines with rates and correct "
              "line arithmetic within INR 0.02. It does not establish quantity completeness.\n"
              "DXF checks inspect entity presence, layer definitions and ezdxf audit results. "
              "The plan geometry audit cross-checks drawn deck length, pier counts and dimension scale. "
              "Advanced plan review also uses the built-in deterministic checks. External AI was excluded to keep data local. "
              "No independent structural design oracle, authority-approved quantity baseline or standards "
              "certification was used. QA false positives and negatives are established only where a submitted "
              "mutation gives an explicit expectation.\n", file=stream)
        print("| Level | Cases | Pass rate | Partial | Fail | 7 core sheets | Mean core sheets | Pricing success | ZIP integrity |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|", sep="\n", file=stream)
        for level, s in stats.items():
            statuses = s["status"]
            print(f"| {level} | {s['cases']} | {statuses.get('Pass', 0)/s['cases']:.1%} | "
                  f"{statuses.get('Partial', 0)} | {statuses.get('Fail', 0)} | {s['all_core_sheets']} | "
                  f"{s['average_core_sheets']} | {s['boq_pricing_success']/s['cases']:.1%} | "
                  f"{s['zip_integrity_pass']} |", file=stream)
        print("\nSee [statistics](statistics.json) for the QA score distribution, timing and recurring flags. "
              "See the [issue inventory](difficulties-and-bugs.md) for observations grouped by category. "
              "The [rectification plan](rectification-plan.md) is included with the run.\n", file=stream)
        print("## Entry-point replays\n", file=stream)
        for r in records:
            for replay in ("entrypoints", "entrypoints-recheck"):
                evidence = out / r["folder"] / "output" / replay / "results.json"
                if evidence.is_file():
                    print(f"- [{r['id']} {replay}](../{r['folder']}/output/{replay}/results.json)", file=stream)
            dimension_recheck = out / r["folder"] / "output" / "dimensions-recheck" / "result.json"
            if dimension_recheck.is_file():
                print(f"- [{r['id']} dimension recheck]"
                      f"(../{r['folder']}/output/dimensions-recheck/result.json)", file=stream)
        print(file=stream)
        for (level, family, mutation), cases in by_cluster.items():
            print(f"## {level.title()} Â· {family} Â· {mutation}\n", file=stream)
            counts = Counter(r["status"] for r in cases)
            print(f"{len(cases)} cases. {counts.get('Pass', 0)} Pass, "
                  f"{counts.get('Partial', 0)} Partial, {counts.get('Fail', 0)} Fail.\n", file=stream)
            for r in cases:
                req, qa, boq = r.get("request", {}), r.get("qa") or {}, r.get("boq") or {}
                link = f"../{r['folder']}"
                print(f"- [{r['id']}]({link}/output/manifest.json) Â· "
                      f"[workbook]({link}/input/submission.xlsx) Â· "
                      f"{' + '.join(req.get('spans_m', [])) or '?'} m, {req.get('skew_deg', '?')}Â° skew, "
                      f"{req.get('foundation', '?')}. Core sheets {', '.join(r.get('core_sheets', [])) or 'none'}. "
                      f"BOQ {boq.get('lines', 0)} lines, {len(boq.get('unpriced', []))} unpriced positive lines. "
                      f"QA {qa.get('score', 'unavailable')}, "
                      f"rules {', '.join(dict.fromkeys(f['check_id'] for f in qa.get('failed_rules', []))) or 'none recorded'}. "
                      f"ZIP {'absent' if not r.get('bundle') else 'audit failed' if r['bundle']['errors'] else 'integrity verified'}. "
                      f"{r['status']}. {'; '.join(r['flags'])}. "
                      f"Plan audit findings {len(plans.get(r['id'], {}).get('findings', []))}.", file=stream)
            print(file=stream)
    plan = ROOT / "docs" / "verification" / "synthetic-engineer-status.md"
    if plan.is_file():
        (report / "rectification-plan.md").write_text(plan.read_text(encoding="utf-8-sig"), encoding="utf-8")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
