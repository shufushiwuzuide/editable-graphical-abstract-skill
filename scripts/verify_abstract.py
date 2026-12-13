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
    CANVAS_W, CANVAS_H, RAMP_X_OFFSET, RAMP_W, RAMP_STRIP_H, area_radius,
    FIGURE_TYPES,
    chart_geometry, chart_row_y, entity_box, load_abstract, load_symbols,
    ramp_colour, ramp_cx, report, value_text, wrap_entity, wrap_statement,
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
    nodes, edges, panels, series, legends, groups = {}, {}, {}, {}, {}, {}
    ramp = {"strip": None, "markers": {}, "ticks": [], "gradients": {}}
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
        if el.get("data-role") in ROLES and el.get("id", "").startswith("panel-") and (
                el.get("data-evidence-quote") is not None
                or el.get("data-panel-status") == "not_supported"):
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
            point = next((c for c in children if tag(c) == "circle" and c.get("data-role") in ("line-point", "scatter-point", "area-disc")), None)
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
            elif point is not None:
                series[el.get("data-series-id")] = {
                    "value": el.get("data-value"), "color": el.get("data-color"),
                    "label": el.get("data-label"), "quote": el.get("data-evidence-quote"),
                    "point_x": float(point.get("data-x")) if point.get("data-x") is not None else None,
                    "point_cx": float(point.get("cx")),
                    "disc_r": float(point.get("data-r")) if point.get("data-r") is not None else None,
                    "rendered_value": texts[0] if texts else "",
                }
        if el.get("data-legend-series-id"):
            rect = next((c for c in children if tag(c) == "rect"), None)
            circle = next((c for c in children if tag(c) == "circle"), None)
            legends[el.get("data-legend-series-id")] = {
                "label": el.get("data-legend-label"), "color": el.get("data-legend-color"),
                "fill": (rect.get("fill") if rect is not None else
                         (circle.get("fill") if circle is not None else None)),
            }
        if el.get("data-role") == "ramp-strip":
            ramp["strip"] = {k: el.get(k) for k in ("data-from", "data-to", "x", "y", "width", "height", "fill")}
        if local == "linearGradient" and el.get("id"):
            ramp["gradients"][el.get("id")] = [
                {"offset": stop.get("offset"), "color": stop.get("stop-color")}
                for stop in children if tag(stop) == "stop"]
        if local == "text" and el.get("data-role") == "ramp-tick":
            ramp["ticks"].append({"fraction": el.get("data-fraction"), "value": el.get("data-value"),
                                  "text": el.text or "", "x": el.get("x"), "y": el.get("y")})
        if el.get("data-ramp-point"):
            circle = next((c for c in children if tag(c) == "circle" and c.get("data-role") == "ramp-marker"), None)
            texts = {c.get("data-role"): (c.text or "") for c in children
                     if tag(c) == "text" and c.get("data-role") in ("ramp-label", "ramp-value")}
            ramp["markers"][el.get("data-ramp-point")] = {
                "circle": circle,
                "series_id": circle.get("data-series-id") if circle is not None else None,
                "value": circle.get("data-value") if circle is not None else None,
                "cx_attr": circle.get("data-cx") if circle is not None else None,
                "cx": circle.get("cx") if circle is not None else None,
                "fill": circle.get("fill") if circle is not None else None,
                "color": circle.get("data-color") if circle is not None else None,
                "label": texts.get("ramp-label", ""),
                "rendered_value": texts.get("ramp-value", ""),
                "quote": el.get("data-evidence-quote"),
            }
        if el.get("data-group-id"):
            rect = next((c for c in children if tag(c) == "rect" and c.get("data-role") == "compartment-group"), None)
            label = next((c.text or "" for c in children if tag(c) == "text" and c.get("data-role") == "group-label"), "")
            groups[el.get("data-group-id")] = {
                "kind": el.get("data-kind"), "label": label,
                "quote": el.get("data-evidence-quote"),
                "rect": (float(rect.get("x")), float(rect.get("y")),
                         float(rect.get("width")), float(rect.get("height"))) if rect is not None else None,
            }
    title = next((el for el in root.iter() if tag(el) == "text" and el.get("data-chart-title") == "true"), None)
    return root, nodes, edges, panels, series, legends, groups, title.text if title is not None else "", ramp


def _numbers(text):
    """Numeric tokens in a rendered string, ignoring panel letters and version-like ids."""
    return {m.group(0) for m in re.finditer(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", text or "")}


def verify_numeric_provenance(root, model, row):
    """Every number on the page must come from a source quote or from a chart value.

    "Material that was not supplied must not be invented" is only enforceable if a number
    without a source is detectable. Axis ticks and value labels produced by the renderer
    are excluded: their provenance is already checked against the model's own numbers.
    Everything else — panel statements, entity labels, relation labels, titles — has to
    appear verbatim in some evidence quote, or it is a number the figure made up.
    """
    quotes = []
    for bucket in ("panels", "entities", "relations"):
        for item in model.get(bucket) or []:
            ev = item.get("evidence") or {}
            quotes.append(str(ev.get("quote") or ""))
    for series in ((model.get("chart") or {}).get("series")) or []:
        quotes.append(str((series.get("evidence") or {}).get("quote") or ""))
        quotes.append(str(series.get("value")))
    corpus = " ".join(quotes)
    allowed = _numbers(corpus)

    # "≈2" or "about 2-fold" is not the number 2: turning it into an exact bar length is
    # the quietest form of inventing data, so approximated values are reported.
    approx = set()
    for m in re.finditer(r"(?:≈|~|约|approx\.?|about|ca\.)\s*(\d+(?:\.\d+)?)", corpus, re.I):
        approx.add(m.group(1))
    chart = model.get("chart") or {}
    chart_values = [str(s.get("value")) for s in chart.get("series") or []]
    approximate_values = [v for v in chart_values
                          if any(v.rstrip("0").rstrip(".") == a.rstrip("0").rstrip(".")
                                 for a in approx)]
    if approximate_values:
        row("value_precision", "chart series", None,
            f"series value(s) {approximate_values} match an approximated quantity in the "
            f"source; the bar reads as exact, keep the hedge in the label or drop the number")
    else:
        row("value_precision", "chart series", True,
            "no series value is presented as exact when the source only approximates it")

    derived_roles = {"axis-tick", "ramp-tick", "series-value", "ramp-value", "axis-unit"}
    unbacked = []
    for el in root.iter():
        if tag(el) != "text":
            continue
        if el.get("data-role") in derived_roles:
            continue
        for token in _numbers(el.text):
            if token not in allowed and token.rstrip("0").rstrip(".") not in {
                    a.rstrip("0").rstrip(".") for a in allowed}:
                unbacked.append({"text": (el.text or "")[:60], "role": el.get("data-role"),
                                 "number": token})
    row("numeric_provenance", "all page numbers", not unbacked,
        f"{len(unbacked)} number(s) not found in any evidence quote: {unbacked[:3]}"
        if unbacked else f"every printed number traces to a source quote ({len(allowed)} seen)")


def verify(model, path, symbols):
    checks = []

    def row(check, target, ok, detail):
        checks.append({"check": check, "target": target,
                       "status": "pass" if ok is True else "fail" if ok is False else "warn",
                       "detail": detail})

    try:
        root, nodes, edges, panels, series, legends, groups, title, ramp = index_svg(path)
    except (OSError, ET.ParseError, TypeError, ValueError) as exc:
        return {"status": "fail", "checks": [{"check": "readable_svg", "target": str(path),
                "status": "fail", "detail": f"cannot parse SVG: {exc}"}], "fail_count": 1, "warn_count": 0}
    row("generator", "svg", root.get("data-generator") == GENERATOR,
        f"expected {GENERATOR}; read {root.get('data-generator')!r}")
    row("title", model["title"], title == model["title"], f"root chart title={title!r}")
    declared = (model.get("visual_thesis") or "").strip()
    meta = next((el for el in root.iter() if tag(el) == "metadata"
                 and el.get("data-role") == "visual-thesis"), None)
    rendered = (meta.text or "").strip() if meta is not None else None
    if declared:
        row("visual_thesis", "root metadata", rendered == declared,
            f"model={declared[:60]!r} rendered={rendered!r}")
    else:
        row("visual_thesis", "root metadata", True,
            "not declared in the model; figure choice stays unstated")
    row("four_panels", "problem/method/results/conclusion", set(panels) == set(ROLES), f"read {list(panels)}")
    figure_type = model.get("figure_type", "graphical_abstract")
    row("figure_type", figure_type, figure_type in FIGURE_TYPES,
        "figure type marks what the results panel expresses; four elements stay intact")
    verify_numeric_provenance(root, model, row)
    for panel in sorted(model["panels"], key=lambda p: ROLES.index(p["role"])):
        role = panel["role"]
        if panel.get("status") == "not_supported":
            # the panel is a drawn gap: check the marker and the note, not a statement
            holder = root.find(f".//*[@id='panel-{role}']")
            rect = holder.find(".//*[@data-role='panel-unsupported']") if holder is not None else None
            notes = [t.text for t in holder.iter()
                     if t.get("data-role") == "panel-unsupported-note"] if holder is not None else []
            note = str(panel.get("note") or "").strip()
            rendered_note = " ".join(x for x in notes if x)
            row("panel_unsupported", role, rect is not None and note[:24] in rendered_note,
                f"placeholder={rect is not None} note={rendered_note[:60]!r}")
            continue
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
        expected_panel = entity.get("panel") or "results"
        row("entity_location", eid,
            n["panel"] == expected_panel and n["slot"] == str(entity["slot"]) and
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

    row("group_count", "groups", len(groups) == len(model.get("groups", [])),
        f"model={len(model.get('groups', []))} svg={len(groups)}")
    for g in model.get("groups", []):
        gid = g["id"]
        if gid not in groups:
            row("group_coverage", gid, False, "compartment group missing from read-back")
            continue
        got = groups[gid]
        ok = (got["kind"] == g.get("kind") and got["label"] == g.get("label")
              and got["quote"] == g.get("evidence", {}).get("quote"))
        row("group_coverage", gid, ok, f"kind={got['kind']!r} label={got['label']!r}")
        rect = got["rect"]
        if rect is None:
            row("group_geometry", gid, False, "compartment rectangle missing")
        else:
            gx, gy, gw, gh = rect
            inside = all(
                mid in nodes and
                nodes[mid]["box"].x >= gx - 0.011 and nodes[mid]["box"].y >= gy - 0.011 and
                nodes[mid]["box"].x + nodes[mid]["box"].w <= gx + gw + 0.011 and
                nodes[mid]["box"].y + nodes[mid]["box"].h <= gy + gh + 0.011
                for mid in g.get("members", []))
            row("group_geometry", gid, inside, "all member entities lie inside the compartment rectangle")

    chart = model.get("chart")
    if chart:
        encoding = chart.get("encoding", "bar")
        chart_el = root.find(f".//*[@id='chart-{chart['id']}']")
        if encoding == "color_ramp":
            ramp_spec = chart.get("ramp") or {}
            spec_ok = (chart_el is not None
                       and chart_el.get("data-unit") == chart["unit"]
                       and is_number_like(chart_el.get("data-domain-min"), chart["domain"][0])
                       and is_number_like(chart_el.get("data-domain-max"), chart["domain"][1])
                       and chart_el.get("data-transform") == "linear"
                       and chart_el.get("data-encoding") == "color_ramp"
                       and norm_hex(chart_el.get("data-ramp-from")) == norm_hex(ramp_spec.get("from"))
                       and norm_hex(chart_el.get("data-ramp-to")) == norm_hex(ramp_spec.get("to")))
            row("chart_scale_definition", chart["id"], spec_ok,
                "unit, domain, linear transform and ramp from/to are preserved")
        elif encoding in ("line", "scatter"):
            spec_ok = (chart_el is not None
                       and chart_el.get("data-unit") == chart["unit"]
                       and is_number_like(chart_el.get("data-domain-min"), chart["domain"][0])
                       and is_number_like(chart_el.get("data-domain-max"), chart["domain"][1])
                       and chart_el.get("data-transform") == "linear"
                       and chart_el.get("data-encoding") == encoding)
            row("chart_scale_definition", chart["id"], spec_ok,
                f"unit, domain and linear transform are preserved for {encoding}")
        elif encoding == "area":
            spec_ok = (chart_el is not None
                       and chart_el.get("data-unit") == chart["unit"]
                       and is_number_like(chart_el.get("data-domain-min"), chart["domain"][0])
                       and is_number_like(chart_el.get("data-domain-max"), chart["domain"][1])
                       and chart_el.get("data-transform") == "area-sqrt"
                       and chart_el.get("data-area-origin") == "zero")
            row("chart_scale_definition", chart["id"], spec_ok,
                "unit, domain, area-sqrt transform and zero-area origin are preserved")
        else:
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
        cond = chart.get("condition")
        cond_el = next((el.text or "" for el in root.iter()
                        if tag(el) == "text" and el.get("data-role") == "condition-label"), None)
        if cond:
            row("chart_condition", chart["id"], cond_el == f"Conditions: {str(cond).strip()}",
                f"rendered condition label={cond_el!r}")
        else:
            row("chart_condition", chart["id"], cond_el is None,
                "no condition declared; no condition label rendered")
        expected_panel_x = PANEL_BOXES["results"][0]
        if encoding == "color_ramp":
            verify_colour_ramp(row, chart, ramp, legends, expected_panel_x)
        else:
            for s in chart["series"]:
                sid = s["id"]
                if sid not in series:
                    row("data_series", sid, False, "series mark is missing")
                    continue
                got = series[sid]
                bx, bw, zero_x, value_x = chart_geometry(s, chart["domain"])
                row("data_value", sid, is_number_like(got["value"], s["value"]), f"SVG value={got['value']}, source model={s['value']}")
                row("data_label", sid,
                    got["rendered_value"] == value_text(s["value"], chart["value_format"]),
                    f"display={got['rendered_value']!r}")
                row("data_evidence", sid, got["quote"] == s.get("evidence", {}).get("quote"), "series point quote matches source model")
                if encoding in ("line", "scatter"):
                    expected_x = expected_panel_x + value_x
                    row("data_position", sid,
                        abs(got["point_x"] - expected_x) < 0.011 and abs(got["point_cx"] - expected_x) < 0.011,
                        f"point x={got['point_x']:.3f}; expected value-position {expected_x:.3f}")
                elif encoding == "area":
                    expected_r = area_radius(s["value"], chart["domain"])
                    row("data_area", sid,
                        got.get("disc_r") is not None and abs(float(got["disc_r"]) - expected_r) < 0.011,
                        f"disc r={got.get('disc_r')}; expected sqrt(value/vmax)*Rmax = {expected_r:.3f}")
                else:
                    expected_x = expected_panel_x + bx
                    row("data_length", sid,
                        abs(got["bar_x"] - expected_x) < 0.011 and abs(got["bar_width"] - bw) < 0.011
                        and abs(got["rect_width"] - bw) < 0.011
                        and abs(got["zero_x"] - zero_x) < 0.011,
                        f"local bar x={got['bar_x']:.3f}, width={got['bar_width']:.3f}; expected {bx:.3f}, {bw:.3f}; zero={zero_x:.3f}")
                    row("data_zero_baseline", sid,
                        abs((expected_panel_x + zero_x) - (expected_panel_x + TRACK_X_OFFSET + TRACK_W * (0 - chart["domain"][0]) / (chart["domain"][1] - chart["domain"][0]))) < 0.002,
                        "zero baseline belongs to declared numeric domain")
                if sid in legends:
                    legend = legends[sid]
                    row("data_legend", sid,
                        got["color"] == s["color"] and legend["color"] == s["color"] and legend["fill"] == s["color"],
                        "mark, legend swatch and legend data attribute use identical source-series colour")
                else:
                    row("data_legend", sid, False, "series legend missing")
                expected_legend_label = s["label"]
                if sid in legends:
                    row("legend_label", sid, legends[sid]["label"] == expected_legend_label, legends[sid]["label"])
    else:
        row("numeric_omission", "chart", not series, "without a source-backed chart there are no fabricated data bars")
    overflow = []
    for el in root.iter():
        if not isinstance(el.tag, str) or tag(el) not in ("rect", "circle", "line", "polyline"):
            continue
        try:
            coords = []
            for key in ("x", "y", "width", "height", "cx", "cy", "x1", "y1", "x2", "y2"):
                if el.get(key) is not None:
                    coords.append(float(el.get(key)))
            if "points" in el.attrib:
                coords += [float(v) for v in el.get("points").replace(",", " ").split()]
        except (TypeError, ValueError):
            continue
        if not coords:
            continue
        if min(coords) < -0.011 or max(coords) > max(CANVAS_W, CANVAS_H) + 0.011:
            overflow.append(el.get("id") or el.get("data-role") or tag(el))
    row("canvas_overflow", "geometry", not overflow,
        f"elements outside the {CANVAS_W:.0f}x{CANVAS_H:.0f} canvas: {overflow[:6]}")
    min_font = None
    for el in root.iter():
        if not isinstance(el.tag, str) or tag(el) != "text":
            continue
        try:
            size = float(el.get("font-size"))
        except (TypeError, ValueError):
            continue
        if min_font is None or size < min_font:
            min_font = size
    row("min_font_size", "legibility", min_font is None or min_font >= 8.0,
        f"smallest rendered text is {min_font if min_font is not None else 'n/a'}pt; template floor is 8pt")
    fails = sum(c["status"] == "fail" for c in checks)
    warns = sum(c["status"] == "warn" for c in checks)
    return {"status": "pass" if fails == 0 else "fail",
            "counts": {"panels": len(panels), "entities": len(nodes), "relations": len(edges),
                       "series": len(series) + len(ramp["markers"])},
            "fail_count": fails, "warn_count": warns, "checks": checks,
            "scientific_judgement": "SVG-to-model consistency is not independent proof that the extracted interpretation matches the original source; source rereading remains required.",
            "verified_at": datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds")}


def is_number_like(actual, expected):
    try:
        return math.isclose(float(actual), float(expected), rel_tol=0, abs_tol=1e-12)
    except (TypeError, ValueError):
        return False


def norm_hex(value):
    return str(value or "").strip().lower()


def verify_colour_ramp(row, chart, ramp, legends, panel_x):
    """Read back a continuous colour ramp; bar-only checks do not apply to this encoding."""
    frm, to = chart["ramp"]["from"], chart["ramp"]["to"]
    domain, fmt, unit = chart["domain"], chart["value_format"], chart["unit"]
    strip = ramp["strip"]
    strip_ok = (strip is not None
                and norm_hex(strip["data-from"]) == norm_hex(frm)
                and norm_hex(strip["data-to"]) == norm_hex(to))
    read = None if strip is None else (strip["data-from"], strip["data-to"])
    row("ramp_strip", chart["id"], strip_ok, f"strip from/to read {read!r}; model {frm!r} -> {to!r}")
    if strip is not None:
        try:
            expected_x = panel_x + RAMP_X_OFFSET
            geo_ok = (abs(float(strip["x"]) - expected_x) < 0.011
                      and abs(float(strip["width"]) - RAMP_W) < 0.011
                      and abs(float(strip["height"]) - RAMP_STRIP_H) < 0.011)
            geo_detail = (f"strip x={strip['x']}, width={strip['width']}, height={strip['height']}; "
                          f"expected x={expected_x:.3f}, width={RAMP_W:.3f}")
        except (TypeError, ValueError):
            geo_ok, geo_detail = False, f"strip geometry unreadable: {strip!r}"
        row("ramp_geometry", chart["id"], geo_ok, geo_detail)
        fill = strip.get("fill") or ""
        match = re.fullmatch(r"url\(#(.+)\)", fill)
        stops = (ramp["gradients"].get(match.group(1)) or []) if match else []
        ends = {"0": norm_hex(frm), "100": norm_hex(to)}
        grad_ok = len(stops) == 2 and all(
            str(stop["offset"]).rstrip("%") in ends
            and norm_hex(stop["color"]) == ends[str(stop["offset"]).rstrip("%")]
            for stop in stops)
        row("ramp_gradient", chart["id"], grad_ok, f"fill={fill!r}; stops={stops!r}")
    ticks = {tick["fraction"]: tick for tick in ramp["ticks"]}
    tick_ok = {"0", "0.5", "1"} <= set(ticks)
    tick_detail = []
    for fraction in ("0", "0.5", "1"):
        expected = float(domain[0]) + float(fraction) * (float(domain[1]) - float(domain[0]))
        tick = ticks.get(fraction)
        text = "" if tick is None else tick["text"]
        ok = (tick is not None and is_number_like(tick["value"], expected)
              and value_text(expected, fmt) in text and unit in text)
        tick_ok = tick_ok and ok
        tick_detail.append(f"{fraction}={text!r}")
    row("ramp_ticks", chart["id"], tick_ok, "domain endpoints/midpoint and unit: " + "; ".join(tick_detail))
    for series in chart["series"]:
        sid = series["id"]
        expected_cx = ramp_cx(series["value"], domain, panel_x)
        interpolated = ramp_colour(series["value"], chart["ramp"], domain)
        allowed_colours = {norm_hex(interpolated)}
        if series.get("color"):
            allowed_colours.add(norm_hex(series["color"]))
        expected_colour = series.get("color") or interpolated
        got = ramp["markers"].get(sid)
        if got is None:
            row("ramp_marker", sid, False, "colour-ramp marker is missing")
            continue
        row("ramp_marker", sid, got["series_id"] == sid, f"marker series-id={got['series_id']!r}")
        row("ramp_value", sid, is_number_like(got["value"], series["value"]),
            f"SVG data-value={got['value']}, source model={series['value']}")
        try:
            cx_delta = abs(float(got["cx"]) - expected_cx)
            attr_delta = abs(float(got["cx_attr"]) - expected_cx)
        except (TypeError, ValueError):
            cx_delta = attr_delta = float("inf")
        row("ramp_position", sid, cx_delta < 0.011 and attr_delta < 0.011,
            f"cx={got['cx']} (data-cx={got['cx_attr']}); expected {expected_cx:.3f} "
            f"= domain_min + (value-domain_min)/(domain_max-domain_min)*width")
        row("ramp_colour", sid,
            norm_hex(got["fill"]) in allowed_colours
            and norm_hex(got["color"]) == norm_hex(got["fill"]),
            f"fill={got['fill']}, data-color={got['color']}; allowed (interpolation or declared)="
            + ", ".join(sorted(allowed_colours)))
        row("ramp_label", sid, got["label"] == series["label"], f"label display={got['label']!r}")
        row("data_label", sid, got["rendered_value"] == value_text(series["value"], fmt),
            f"display={got['rendered_value']!r}")
        row("data_evidence", sid, got["quote"] == series.get("evidence", {}).get("quote"),
            "ramp point quote matches source model")
        if sid in legends:
            legend = legends[sid]
            row("data_legend", sid,
                norm_hex(legend["color"]) == norm_hex(expected_colour)
                and norm_hex(legend["fill"]) == norm_hex(expected_colour)
                and legend["label"] == series["label"],
                "ramp marker, legend swatch and legend data attribute use the value-derived colour")
        else:
            row("data_legend", sid, False, "series legend missing")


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
