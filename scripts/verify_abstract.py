#!/usr/bin/env python3
"""Independently read an exported SVG back against a graphical-abstract model."""
from __future__ import annotations

import argparse
import datetime
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from abstract_lib import (
    ROLES, ROLE_INFO, PANEL_BOXES, TRACK_X_OFFSET, TRACK_W, GENERATOR,
    chart_geometry, chart_row_y, entity_box, load_abstract, load_symbols,
    report, value_text, wrap_entity, wrap_statement,
)
from abstract_geometry import Box

NS = "{http://www.w3.org/2000/svg}"
AXIS_RE = re.compile(r"M\s*(-?[\d.]+),(-?[\d.]+)\s+(-?[\d.]+),(-?[\d.]+)")


def tag(el):
    return el.tag.rsplit("}", 1)[-1]


def txt(el, size):
    return any(tag(c) == "text" and (c.text or "") == size for c in el)


def index_svg(path):
    root = ET.parse(path).getroot()
    nodes, edges, panels, series, legends = {}, {}, {}, {}, {}
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        local, children = tag(el), list(el)
        if el.get("data-entity-id"):
            rect = next((c for c in children if tag(c) == "rect"), None)
            if rect is None:
                continue
            x, y = float(rect.get("x")), float(rect.get("y"))
            w, h = float(rect.get("width")), float(rect.get("height"))
            nodes[el.get("data-entity-id")] = {
                "box": Box(el.get("data-entity-id"), x, y, w, h),
                "label": el.get("data-label"), "panel": el.get("data-panel-role"),
                "slot": el.get("data-slot"), "kind": el.get("data-kind"),
                "bio_class": el.get("data-bio-class"),
                "authoritative_id": el.get("data-authoritative-id"),
                "compartment": el.get("data-compartment"),
                "evidence_quote": el.get("data-evidence-quote"),
                "texts": [(c.text or "") for c in children if tag(c) == "text"],
            }
        if el.get("data-relation-id"):
            paths = [c for c in children if tag(c) == "path" and c.get("stroke") != "none"]
            path = paths[0] if paths else None
            axis = next((c for c in children if tag(c) == "path" and c.get("data-role") == "edge-axis"), None)
            m = AXIS_RE.search((axis.get("d") if axis is not None else "") or "")
            edges[el.get("data-relation-id")] = {
                "from": el.get("data-from"), "to": el.get("data-to"),
                "type": el.get("data-type"), "direction": el.get("data-direction"),
                "panel": el.get("data-panel-role"),
                "evidence_quote": el.get("data-evidence-quote"),
                "end": (path.get("marker-end") if path is not None else None),
                "start": (path.get("marker-start") if path is not None else None),
                "dash": (path.get("stroke-dasharray") if path is not None else None),
                "stroke": path.get("stroke") if path is not None else None,
                "axis": tuple(float(v) for v in m.groups()) if m else None,
            }
        if el.get("data-role") in ROLES and el.get("data-evidence-quote") is not None and el.get("id", "").startswith("panel-"):
            rect = next((c for c in children if tag(c) == "rect"), None)
            statements = [c for c in children if tag(c) == "text" and c.get("data-role") == "panel-statement"]
            statements.sort(key=lambda c: int(c.get("data-line-index", 0)))
            panels[el.get("data-role")] = {
                "quote": el.get("data-evidence-quote"),
                "locator": el.get("data-evidence-locator"),
                "statement": [(c.text or "") for c in statements],
                "rect": rect,
            }
        if el.get("data-series-id"):
            bar = next((c for c in children if tag(c) == "rect" and c.get("data-role") == "data-bar"), None)
            texts = [c.text or "" for c in children if tag(c) == "text" and c.get("data-role") == "series-value"]
            if bar is not None:
                series[el.get("data-series-id")] = {
                    "value": el.get("data-value"), "color": el.get("data-color"),
                    "label": el.get("data-label"), "quote": el.get("data-evidence-quote"),
                    "bar_x": float(bar.get("x")), "bar_width": float(bar.get("data-width")),
                    "rect_width": float(bar.get("width")),
                    "zero_x": float(bar.get("data-zero-x")),
                    "rendered_value": texts[0] if texts else "",
                }
        if el.get("data-legend-series-id"):
            rect = next((c for c in children if tag(c) == "rect"), None)
            legends[el.get("data-legend-series-id")] = {
                "label": el.get("data-legend-label"), "color": el.get("data-legend-color"),
                "fill": rect.get("fill") if rect is not None else None,
            }
    title = next((el for el in root.iter() if tag(el) == "text" and el.get("data-chart-title") == "true"), None)
    return root, nodes, edges, panels, series, legends, title.text if title is not None else ""


def verify(model, path, symbols):
    checks = []

    def row(check, target, ok, detail):
        checks.append({"check": check, "target": target,
                       "status": "pass" if ok is True else "fail" if ok is False else "warn",
                       "detail": detail})

    try:
        root, nodes, edges, panels, series, legends, title = index_svg(path)
    except (OSError, ET.ParseError, TypeError, ValueError) as exc:
        return {"status": "fail", "checks": [{"check": "readable_svg", "target": str(path),
                "status": "fail", "detail": f"cannot parse SVG: {exc}"}], "fail_count": 1, "warn_count": 0}
    row("generator", "svg", root.get("data-generator") == GENERATOR,
        f"expected {GENERATOR}; read {root.get('data-generator')!r}")
    row("title", model["title"], title == model["title"], f"root chart title={title!r}")
    row("four_panels", "problem/method/results/conclusion", set(panels) == set(ROLES), f"read {list(panels)}")
    for panel in sorted(model["panels"], key=lambda p: ROLES.index(p["role"])):
        role = panel["role"]
        if role not in panels:
            row("panel_evidence", role, False, "panel missing from read-back")
            continue
        got = panels[role]
        expected = wrap_statement(panel)
        row("panel_statement", role, got["statement"] == expected, f"source statement lines={got['statement']!r}")
        row("panel_evidence", role,
            got["quote"] == panel["evidence"].get("quote") and got["locator"] == panel["evidence"].get("locator"),
            "panel quote and locator match model")
        rect, expected_rect = got["rect"], PANEL_BOXES[role]
        dimensions = tuple(float(rect.get(k)) for k in ("x", "y", "width", "height"))
        row("panel_layout", role, dimensions == expected_rect, f"read {dimensions}, expected {expected_rect}")
    row("entity_count", "entities", len(nodes) == len(model["entities"]), f"model={len(model['entities'])} svg={len(nodes)}")
    for entity in model["entities"]:
        eid = entity["id"]
        if eid not in nodes:
            row("entity_coverage", eid, False, "missing editable node")
            continue
        n = nodes[eid]
        ok = n["label"] == entity["label"] and n["texts"] == wrap_entity(entity)
        row("entity_coverage", eid, ok, f"data-label={n['label']!r}; text={n['texts']!r}")
        row("entity_location", eid,
            n["panel"] == entity["panel"] and n["slot"] == str(entity["slot"]) and
            all(abs(a - b) < 0.011 for a, b in zip(
                (n["box"].x, n["box"].y, n["box"].w, n["box"].h), entity_box(entity))),
            "panel slot and computed rectangle match")
        row("entity_evidence", eid, n["evidence_quote"] == entity.get("evidence", {}).get("quote"),
            "element source quote retained")
        for key in ("kind", "bio_class", "authoritative_id", "compartment"):
            if entity.get(key):
                row("scientific_identity", f"{eid}/{key}", n[key] == str(entity[key]), f"read {n[key]!r}")
    row("relation_count", "relations", len(edges) == len(model["relations"]), f"model={len(model['relations'])} svg={len(edges)}")
    for r in model["relations"]:
        rid, typ, direction = r["id"], r["type"], r["direction"]
        if rid not in edges or r["from"] not in nodes or r["to"] not in nodes:
            row("relation_coverage", rid, False, "edge or semantic endpoint missing")
            continue
        e = edges[rid]
        ok = (e["from"], e["to"], e["type"], e["direction"]) == (r["from"], r["to"], typ, direction)
        row("relation_coverage", rid, ok, "source/target/type/direction fields match")
        row("relation_evidence", rid, e["evidence_quote"] == r.get("evidence", {}).get("quote"), "edge quote retained")
        spec = symbols["relation_types"][typ]
        end, start = spec.get("end"), spec.get("start")
        if direction == "unknown":
            end = start = None
        elif direction == "B_to_A":
            end, start = spec.get("start"), spec.get("end")
        elif direction == "both":
            start = end or start
        expected_end = f"url(#{symbols['markers'][end]['svg_id']})" if end else None
        expected_start = f"url(#{symbols['markers'][start]['svg_id']})" if start else None
        row("marker_semantics", rid, e["end"] == expected_end and e["start"] == expected_start,
            f"end={e['end']}, start={e['start']}; expected {expected_end}, {expected_start}")
        row("stream_semantics", rid, e["stroke"] == spec.get("color", "#1F2933"), f"stroke={e['stroke']}")
        dashed = direction == "unknown" or spec.get("line") == "dashed" or not r.get("direct", True)
        row("line_semantics", rid, bool(e["dash"]) == dashed, f"stroke-dasharray={e['dash']}")
        if e["axis"] and (expected_end or expected_start):
            x1, y1, x2, y2 = e["axis"]
            a, b = nodes[r["from"]]["box"], nodes[r["to"]]["box"]

            def dist(x, y, box):
                return math.hypot(x - box.cx, y - box.cy)
            dest_a = math.hypot(x2 - b.cx, y2 - b.cy) <= math.hypot(x2 - a.cx, y2 - a.cy)
            dest_b = not dest_a
            geometry_ok = ((dest_a and expected_end) or (dest_b and expected_start)) if direction != "unknown" else True
            row("arrow_geometry", rid, geometry_ok,
                "read-back arrowhead is on semantic target's side")
        if not expected_end:
            row("arrow_geometry", rid, True, "no directed arrow is claimed, as specified by symbol library")
        # Legend semantic details for each used type.
        legend = root.find(f".//*[@id='legend-item-{typ}']")
        row("legend_relation_type", rid, legend is not None, f"legend item for {typ} must exist")
        if legend is not None:
            sample = next((c for c in legend if tag(c) == "line"), None)
            spec_colour = spec.get("color", "#1F2933")
            legend_end_key = spec.get("end")  # legend always illustrates canonical A_to_B
            legend_end = (f"url(#{symbols['markers'][legend_end_key]['svg_id']})"
                          if legend_end_key else None)
            sample_ok = (sample is not None and sample.get("stroke") == spec_colour
                         and sample.get("marker-end") == legend_end
                         and bool(sample.get("stroke-dasharray")) == (spec.get("line") == "dashed"))
            row("legend_style", rid, sample_ok, "legend stroke, dash and marker match the shared relation type")

    chart = model.get("chart")
    if chart:
        chart_el = root.find(f".//*[@id='chart-{chart['id']}']")
        spec_ok = (chart_el is not None
                   and chart_el.get("data-unit") == chart["unit"]
                   and is_number_like(chart_el.get("data-domain-min"), chart["domain"][0])
                   and is_number_like(chart_el.get("data-domain-max"), chart["domain"][1])
                   and chart_el.get("data-transform") == "linear"
                   and chart_el.get("data-length-origin") == "zero")
        row("chart_scale_definition", chart["id"], spec_ok, "unit, domain, linear transform and zero-length origin are preserved")
        axis_unit = next((el.text or "" for el in root.iter()
                          if tag(el) == "text" and el.get("data-role") == "axis-unit"), "")
        row("chart_unit", chart["id"], axis_unit == chart["unit"], f"axis unit={axis_unit!r}")
        expected_panel_x = PANEL_BOXES["results"][0]
        for s in chart["series"]:
            sid = s["id"]
            if sid not in series:
                row("data_series", sid, False, "series bar is missing")
                continue
            got = series[sid]
            bx, bw, zero_x, _ = chart_geometry(s, chart["domain"])
            expected_x = expected_panel_x + bx
            row("data_value", sid, is_number_like(got["value"], s["value"]), f"SVG value={got['value']}, source model={s['value']}")
            row("data_label", sid,
                got["rendered_value"] == value_text(s["value"], chart["value_format"]),
                f"display={got['rendered_value']!r}")
            row("data_length", sid,
                abs(got["bar_x"] - expected_x) < 0.011 and abs(got["bar_width"] - bw) < 0.011
                and abs(got["rect_width"] - bw) < 0.011
                and abs(got["zero_x"] - zero_x) < 0.011,
                f"local bar x={got['bar_x']:.3f}, width={got['bar_width']:.3f}; expected {bx:.3f}, {bw:.3f}; zero={zero_x:.3f}")
            row("data_zero_baseline", sid,
                abs((expected_panel_x + zero_x) - (expected_panel_x + TRACK_X_OFFSET + TRACK_W * (0 - chart["domain"][0]) / (chart["domain"][1] - chart["domain"][0]))) < 0.002,
                "zero baseline belongs to declared numeric domain")
            row("data_evidence", sid, got["quote"] == s.get("evidence", {}).get("quote"), "series point quote matches source model")
            if sid in legends:
                legend = legends[sid]
                row("data_legend", sid,
                    got["color"] == s["color"] and legend["color"] == s["color"] and legend["fill"] == s["color"],
                    "bar, legend swatch and legend data attribute use identical source-series colour")
            else:
                row("data_legend", sid, False, "series legend missing")
            expected_legend_label = s["label"]
            if sid in legends:
                row("legend_label", sid, legends[sid]["label"] == expected_legend_label, legends[sid]["label"])
    else:
        row("numeric_omission", "chart", not series, "without a source-backed chart there are no fabricated data bars")
    fails = sum(c["status"] == "fail" for c in checks)
    warns = sum(c["status"] == "warn" for c in checks)
    return {"status": "pass" if fails == 0 else "fail",
            "counts": {"panels": len(panels), "entities": len(nodes), "relations": len(edges), "series": len(series)},
            "fail_count": fails, "warn_count": warns, "checks": checks,
            "scientific_judgement": "SVG-to-model consistency is not independent proof that the extracted interpretation matches the original source; source rereading remains required.",
            "verified_at": datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds")}


def is_number_like(actual, expected):
    try:
        return math.isclose(float(actual), float(expected), rel_tol=0, abs_tol=1e-12)
    except (TypeError, ValueError):
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model")
    ap.add_argument("svg")
    ap.add_argument("--out")
    args = ap.parse_args()
    try:
        model = load_abstract(args.model)
        symbols = load_symbols()
        validation = report(model, symbols)
        if validation["status"] == "errors":
            payload = {"status": "fail", "fail_count": 1, "warn_count": 0,
                       "checks": [{"check": "model_precheck", "target": args.model, "status": "fail", "detail": validation["findings"]}]}
            exit_code = 1
        else:
            payload = verify(model, args.svg, symbols)
            exit_code = 0 if payload["status"] == "pass" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        payload = {"status": "fail", "fail_count": 1, "warn_count": 0,
                   "checks": [{"check": "input_unreadable", "target": args.model, "status": "fail", "detail": str(exc)}]}
        exit_code = 2
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
