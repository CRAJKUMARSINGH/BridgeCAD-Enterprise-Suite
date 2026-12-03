"""Check exported plan geometry and native dimension scale against each submission."""
from __future__ import annotations

import argparse
import json
import math
import re
import time

from synthetic_engineer_suite import BUILD, ROOT, write_json

SCALE = re.compile(r"\bSCALE\s*:?[ ]*1\s*:\s*(\d+)\b", re.IGNORECASE)


def audit(path, request):
    import ezdxf

    model = ezdxf.readfile(path)
    space = model.modelspace()
    scales = {int(match[1]) for text in space.query("TEXT") for match in SCALE.finditer(text.dxf.text)}
    findings = []
    facts = {}
    if len(scales) != 1 or 0 in scales:
        return facts, [f"Plan has no unique positive declared scale: {sorted(scales)}"]
    scale = scales.pop()
    facts["declared_scale_denominator"] = scale
    styles = sorted({
        round(model.dimstyles.get(dim.dxf.dimstyle).dxf.dimlfac, 8)
        for dim in space.query("DIMENSION") if dim.dxf.dimstyle == "BRIDGE_DIM"
    })
    facts["native_dimension_factors"] = styles
    expected_factor = scale / 1000
    if styles and styles != [expected_factor]:
        findings.append(f"Native dimension factor {styles} disagrees with plan scale 1:{scale}; expected {expected_factor}")
    deck = list(space.query('LWPOLYLINE[layer=="SUPER-DECK"]'))
    spans = [float(span) for span in request["spans_m"]]
    vertices = list(deck[0].get_points("xy")) if len(deck) == 1 else []
    closed = bool(vertices) and (deck[0].closed or math.dist(vertices[0], vertices[-1]) < 1e-6)
    if len(vertices) == 5 and math.dist(vertices[0], vertices[-1]) < 1e-6:
        vertices.pop()
    if len(vertices) != 4 or not closed:
        findings.append(f"Expected one closed quadrilateral SUPER-DECK outline, found {len(deck)} candidates")
    else:
        tolerance_m = 0.015
        # The alignment is horizontal even when a short deck is wider than it is long.
        edges = zip(vertices, [*vertices[1:], vertices[0]])
        longitudinal = sorted(
            abs(float(b[0] - a[0])) * scale / 1000 for a, b in edges
            if abs(b[1] - a[1]) < 1e-6
        )
        length = sum(spans)
        facts["deck_long_edges_m"] = longitudinal
        if len(longitudinal) != 2 or any(abs(edge - length) > tolerance_m for edge in longitudinal):
            findings.append(f"Measured longitudinal deck edges {longitudinal} m disagree with submitted extent {length} m")
    piers = [poly for poly in space.query('LWPOLYLINE[layer=="SUB-PIER"]') if len(poly) >= 3]
    facts["pier_polylines"] = len(piers)
    if len(piers) != len(spans) - 1:
        findings.append(f"Plan has {len(piers)} SUB-PIER outlines; span count implies {len(spans) - 1}")
    return facts, findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    parser.add_argument("--expected", type=int, default=453)
    args = parser.parse_args()
    visited = set()
    while len(visited) < args.expected:
        manifests = set((ROOT / "outputs").glob(f"{args.run_id}_*/output/manifest.json"))
        for manifest in sorted(manifests - visited):
            result = manifest.parent / "plan-geometry-audit.json"
            record = json.loads(manifest.read_text(encoding="utf-8"))
            plan = manifest.parent / "drawings" / "submission_Sheet1_Plan.dxf"
            item = {"build": BUILD, "id": record["id"], "plan": plan.is_file()}
            if item["plan"]:
                try:
                    item["facts"], item["findings"] = audit(plan, record["request"])
                except Exception as exc:
                    item["findings"] = [f"Plan inspection failed: {type(exc).__name__}: {exc}"]
            write_json(result, item)
            visited.add(manifest)
        if len(visited) < args.expected:
            time.sleep(5)
    print(f"Plan audit recorded for {len(visited)} sessions.")


if __name__ == "__main__":
    main()
