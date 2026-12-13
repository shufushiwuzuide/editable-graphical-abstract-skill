#!/usr/bin/env python3
"""Shared schema, source checks and panel geometry for graphical abstracts."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from xml.sax.saxutils import quoteattr

from schematic_lib import wrap_label, load_symbols

GENERATOR = "editable-graphical-abstract 1.0"
ROLES = ("problem", "method", "results", "conclusion")
ROLE_INFO = {
    "problem": ("A", "RESEARCH QUESTION"),
    "method": ("B", "METHOD / APPROACH"),
    "results": ("C", "CORE RESULTS"),
    "conclusion": ("D", "CONCLUSION"),
}
FIGURE_TYPES = ("graphical_abstract", "mechanism", "schematic", "flowchart", "chart")
FIGURE_TYPE_INFO = {
    "graphical_abstract": "Four-panel graphical abstract",
    "mechanism": "Biological mechanism / pathway",
    "schematic": "Schematic diagram",
    "flowchart": "Flowchart",
    "chart": "Data chart",
}
CANVAS_W, CANVAS_H = 1200.0, 800.0
PANEL_W, PANEL_H = 560.0, 282.0
PANEL_BOXES = {
    "problem": (32.0, 86.0, PANEL_W, PANEL_H),
    "method": (608.0, 86.0, PANEL_W, PANEL_H),
    "results": (32.0, 390.0, PANEL_W, PANEL_H),
    "conclusion": (608.0, 390.0, PANEL_W, PANEL_H),
}
SINGLE_BOX = (32.0, 86.0, 1136.0, 586.0)
PANEL_COLORS = {
    "problem": "#2563EB", "method": "#0F766E",
    "results": "#B45309", "conclusion": "#6D28D9",
}
TRACK_X_OFFSET, TRACK_W = 164.0, 292.0
CHART_Y_OFFSET = 174.0
BAR_ROW_H = 24.0
# Continuous colour-ramp encoding (encoding="color_ramp"). Offsets are relative to
# the results panel origin, like the bar track above, so both encodings share a frame.
RAMP_X_OFFSET, RAMP_W = 96.0, 400.0
RAMP_Y_OFFSET = 176.0
RAMP_STRIP_H = 12.0
RAMP_MARKER_R = 7.5
CHART_ENCODINGS = ("bar", "color_ramp", "line", "scatter")
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
FORMAT_RE = re.compile(r"^\{:\.(?:[0-9]|[1-5][0-9]|60)[fg]\}$")
ENTITY_KINDS = {
    "object", "material", "molecule", "cell", "sample", "method",
    "process", "result", "conclusion", "decision", "other",
    # biological-source figures (e.g. figure03 pathways / mechanisms)
    "protein", "gene", "receptor", "complex", "small_molecule",
    "compartment", "tissue",
}
GROUP_KINDS = ("compartment", "membrane")


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def ok_quote(obj):
    return isinstance(obj, dict) and bool(str(obj.get("quote") or "").strip())


def load_abstract(path):
    with open(path, encoding="utf-8-sig") as f:
        model = json.load(f)
    if not isinstance(model, dict):
        raise ValueError("graphical-abstract model must be a JSON object")
    model.setdefault("title", "Source-bound graphical abstract")
    model.setdefault("figure_type", "graphical_abstract")
    model.setdefault("panels", [])
    model.setdefault("entities", [])
    model.setdefault("relations", [])
    model.setdefault("groups", [])
    model.setdefault("chart", None)
    model.setdefault("uncertainties", [])
    model.setdefault("visual_thesis", "")
    for panel in model["panels"]:
        if isinstance(panel, dict):
            panel.setdefault("id", panel.get("role", ""))
            panel.setdefault("title", "")
            panel.setdefault("statement", "")
            panel["evidence"] = panel.get("evidence") or {}
    for entity in model["entities"]:
        if isinstance(entity, dict):
            entity.setdefault("label", entity.get("id", ""))
            entity.setdefault("kind", "other")
            entity.setdefault("type", "")
            entity["evidence"] = entity.get("evidence") or {}
    for relation in model["relations"]:
        if isinstance(relation, dict):
            relation.setdefault("direction", "A_to_B")
            relation.setdefault("label", "")
            relation.setdefault("direct", True)
            relation["evidence"] = relation.get("evidence") or {}
    chart = model.get("chart")
    if isinstance(chart, dict):
        chart.setdefault("id", "result-chart")
        chart.setdefault("panel", "results")
        chart.setdefault("unit", "")
        chart.setdefault("value_format", "{:.6g}")
        for s in chart.get("series", []):
            if isinstance(s, dict):
                s["evidence"] = s.get("evidence") or s.get("data_evidence") or {}
    return model


def panel_origin(role):
    x, y, _, _ = PANEL_BOXES[role]
    return x, y


def entity_box(entity, figure_type="graphical_abstract"):
    """Deterministic slot placement.

    Four-panel figures give six slots per panel. Non-four-panel figures (mechanism,
    schematic, flowchart, chart) place up to twelve entities on one full-width grid,
    so a pathway or flow does not have to be squeezed into a problem/method/results/
    conclusion frame the source never claimed.
    """
    if figure_type == "graphical_abstract":
        if entity.get("slot") not in range(6):
            return None
        x, y = panel_origin(entity["panel"])
        slot = int(entity["slot"])
        col, row = slot % 3, slot // 3
        cell_w = (PANEL_W - 36.0) / 3.0
        width, height = 158.0, 45.0
        left = x + 18.0 + col * cell_w + (cell_w - width) / 2.0
        top = y + 117.0 + row * 66.0
        return left, top, width, height
    if entity.get("slot") not in range(12):
        return None
    x, y = SINGLE_BOX[0], SINGLE_BOX[1]
    slot = int(entity["slot"])
    col, row = slot % 4, slot // 4
    cell_w = (SINGLE_BOX[2] - 36.0) / 4.0
    width, height = 250.0, 45.0
    left = x + 18.0 + col * cell_w + (cell_w - width) / 2.0
    top = y + 30.0 + row * 70.0
    return left, top, width, height


def chart_geometry(series, domain):
    xmin, xmax = (float(v) for v in domain)
    zero_ratio = (0.0 - xmin) / (xmax - xmin)
    value_ratio = (float(series["value"]) - xmin) / (xmax - xmin)
    zero_x = TRACK_X_OFFSET + zero_ratio * TRACK_W
    value_x = TRACK_X_OFFSET + value_ratio * TRACK_W
    return min(zero_x, value_x), abs(value_x - zero_x), zero_x, value_x


def chart_row_y(index):
    return CHART_Y_OFFSET + index * BAR_ROW_H


def hex_to_rgb(color):
    text = str(color).lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#" + "".join(f"{max(0, min(255, int(round(c)))):02X}" for c in rgb)


def ramp_ratio(value, domain):
    """Linear position of a value inside the declared domain (0 at min, 1 at max)."""
    return (float(value) - float(domain[0])) / (float(domain[1]) - float(domain[0]))


def ramp_colour(value, ramp, domain):
    """sRGB channel interpolation from ramp.from at domain min to ramp.to at domain max.

    Kept in sRGB (not a perceptual space) so the renderer and the read-back verifier
    recompute exactly the same deterministic hex value from the same model numbers.
    """
    ratio = ramp_ratio(value, domain)
    start, end = hex_to_rgb(ramp["from"]), hex_to_rgb(ramp["to"])
    return rgb_to_hex(tuple(start[i] + (end[i] - start[i]) * ratio for i in range(3)))


def ramp_cx(value, domain, panel_x):
    """Absolute canvas x of a ramp marker; shared by renderer and verifier."""
    return panel_x + RAMP_X_OFFSET + ramp_ratio(value, domain) * RAMP_W


def colour_distance(a, b):
    """Largest per-channel difference (0-255) between two #RRGGBB colours."""
    return max(abs(x - y) for x, y in zip(hex_to_rgb(a), hex_to_rgb(b)))


def value_text(value, value_format="{:.6g}"):
    return value_format.format(float(value))


def wrap_statement(panel):
    return wrap_label(str(panel.get("statement") or ""), 510.0, 10.5)[:3]


def wrap_title(panel):
    return wrap_label(str(panel.get("title") or ""), 450.0, 16.0)[:1]


def wrap_entity(entity):
    return wrap_label(str(entity.get("label") or ""), 142.0, 10.0)[:3]


def attrs(evidence, prefix="data-evidence"):
    values = (
        (prefix + "-quote", evidence.get("quote")),
        (prefix + "-locator", evidence.get("locator")),
        (prefix + "-source", evidence.get("source")),
    )
    if evidence.get("doi"):
        values.append((prefix + "-doi", evidence["doi"]))
    return "".join(f' {key}={quoteattr(str(value))}' for key, value in values if value)


def valid_evidence(findings, obj, code, detail, entity_warning=False):
    severity = "warn" if entity_warning else "error"
    if not ok_quote(obj.get("evidence")):
        findings.append({"severity": severity, "code": code, "detail": detail})


def check_abstract(model, symbols=None):
    findings = []
    symbols = symbols or load_symbols()
    known_types = set(symbols["relation_types"])
    role_seen, ids, slot_seen = {}, set(), set()
    if not str(model.get("title") or "").strip():
        findings.append({"severity": "error", "code": "title_missing", "detail": "title is required"})
    figure_type = model.get("figure_type", "graphical_abstract")
    if figure_type not in FIGURE_TYPES:
        findings.append({"severity": "error", "code": "figure_type",
                         "detail": f"figure_type {figure_type!r} must be one of {FIGURE_TYPES}"})
        figure_type = "graphical_abstract"
    thesis = model.get("visual_thesis")
    if thesis in (None, ""):
        findings.append({"severity": "warn", "code": "visual_thesis_missing",
                         "detail": "state in one sentence why this arrangement of the material "
                                   "supports the conclusion; the reading task grades figure choice"})
    elif not isinstance(thesis, str):
        findings.append({"severity": "error", "code": "visual_thesis_type",
                         "detail": "visual_thesis must be a string"})
    elif len(thesis.strip()) > 240:
        findings.append({"severity": "error", "code": "visual_thesis_length",
                         "detail": f"visual_thesis is {len(thesis.strip())} chars; keep it under 240 "
                                   "so it stays one argument, not a summary of the paper"})
    panels = model.get("panels") or []
    for p in panels:
        if not isinstance(p, dict):
            findings.append({"severity": "error", "code": "invalid_panel", "detail": "each panel must be an object"})
            continue
        role = p.get("role")
        if role not in ROLES:
            findings.append({"severity": "error", "code": "invalid_panel_role", "detail": f"unrecognized panel role {role!r}"})
            continue
        if role in role_seen:
            findings.append({"severity": "error", "code": "duplicate_panel_role", "detail": role})
        role_seen[role] = p
        if p.get("status") == "not_supported":
            # a panel the material does not support is drawn as a labelled gap, not invented
            note = str(p.get("note") or "").strip()
            if not note:
                findings.append({"severity": "error", "code": "unsupported_panel_no_note",
                                 "detail": f"panel {role} is marked not_supported; say what the "
                                           "material does not report"})
            elif len(note) > 120:
                findings.append({"severity": "warn", "code": "unsupported_note_long",
                                 "detail": f"panel {role} note is {len(note)} chars; keep it short"})
            continue
        valid_evidence(findings, p, "panel_no_evidence", f"panel {role} has no verbatim evidence quote")
        if len(wrap_statement(p)) > 2:
            findings.append({"severity": "warn", "code": "statement_near_limit",
                             "detail": f"panel {role} statement uses three lines; inspect legibility"})
        if not p.get("statement"):
            findings.append({"severity": "error", "code": "statement_missing", "detail": f"panel {role} has no statement"})
    if figure_type == "graphical_abstract":
        for role in ROLES:
            if role not in role_seen:
                findings.append({"severity": "error", "code": "required_panel_missing",
                                 "detail": f"the required panel '{role}' is missing"})
    chart = model.get("chart")
    chart_series = chart.get("series", []) if isinstance(chart, dict) else []
    if chart and not isinstance(chart, dict):
        findings.append({"severity": "error", "code": "invalid_chart", "detail": "chart must be null or an object"})
    if len(chart_series) == 0 and chart:
        findings.append({"severity": "error", "code": "chart_empty", "detail": "chart.series must contain actual source observations"})
    used_relation_types = {r.get("type") for r in model.get("relations", []) if isinstance(r, dict)}
    if len(used_relation_types) > 4:
        findings.append({"severity": "error", "code": "too_many_relation_channels",
                         "detail": "at most four distinct relation types fit this single-page template; reduce only after preserving their evidence in result.json"})
    for e in model.get("entities", []):
        if not isinstance(e, dict):
            findings.append({"severity": "error", "code": "invalid_entity", "detail": "each entity must be an object"})
            continue
        eid = e.get("id")
        if not eid or eid in ids:
            findings.append({"severity": "error", "code": "entity_id", "detail": f"missing/duplicate entity id {eid!r}"})
        ids.add(eid)
        panel = e.get("panel")
        if panel not in ROLES:
            if figure_type == "graphical_abstract" or panel is not None:
                findings.append({"severity": "error", "code": "entity_panel", "detail": f"entity {eid} has unknown panel {panel!r}"})
                continue
            panel = "results"  # non-four-panel figures share one full-width canvas
        slot = e.get("slot")
        slot_max = 12 if figure_type != "graphical_abstract" else (3 if panel == "results" and chart_series else 6)
        if not isinstance(slot, int) or isinstance(slot, bool) or not 0 <= slot < slot_max:
            findings.append({"severity": "error", "code": "entity_slot",
                             "detail": f"entity {eid} slot={slot!r}; this figure exposes slots 0..{slot_max - 1}"})
        elif (panel, slot) in slot_seen:
            findings.append({"severity": "error", "code": "entity_slot_collision", "detail": f"{panel} slot {slot} contains two entities"})
        else:
            slot_seen.add((panel, slot))
        if e.get("kind") not in ENTITY_KINDS:
            findings.append({"severity": "error", "code": "entity_kind", "detail": f"entity {eid} kind {e.get('kind')!r} is unsupported"})
        if len(wrap_entity(e)) > 2:
            findings.append({"severity": "warn", "code": "label_near_limit", "detail": f"entity {eid} label uses three lines"})
        valid_evidence(findings, e, "entity_no_evidence", f"entity {eid} has no source quote", True)
        color = e.get("color")
        if color and not HEX_RE.fullmatch(str(color)):
            findings.append({"severity": "error", "code": "invalid_colour", "detail": f"entity {eid} colour must be #RRGGBB"})
    entity_ids = {str(e.get("id")) for e in model.get("entities", []) if isinstance(e, dict)}
    group_seen = set()
    for g in model.get("groups", []):
        if not isinstance(g, dict):
            findings.append({"severity": "error", "code": "invalid_group", "detail": "each group must be an object"})
            continue
        gid = g.get("id")
        if not gid or gid in group_seen:
            findings.append({"severity": "error", "code": "group_id", "detail": f"missing/duplicate group id {gid!r}"})
        group_seen.add(gid)
        if g.get("kind") not in GROUP_KINDS:
            findings.append({"severity": "error", "code": "group_kind",
                             "detail": f"group {gid} kind {g.get('kind')!r} must be one of {GROUP_KINDS}"})
        if not str(g.get("label") or "").strip():
            findings.append({"severity": "error", "code": "group_label", "detail": f"group {gid} has no label"})
        members = g.get("members")
        if not isinstance(members, list) or not members:
            findings.append({"severity": "error", "code": "group_members",
                             "detail": f"group {gid} needs a non-empty members list of entity ids"})
        else:
            for mid in members:
                if str(mid) not in entity_ids:
                    findings.append({"severity": "error", "code": "group_member_unknown",
                                     "detail": f"group {gid} member {mid!r} is not a known entity id"})
        valid_evidence(findings, g, "group_no_evidence", f"group {gid} has no verbatim evidence quote")
    for r in model.get("relations", []):
        if not isinstance(r, dict):
            findings.append({"severity": "error", "code": "invalid_relation", "detail": "each relation must be an object"})
            continue
        rid = r.get("id")
        if not rid or rid in ids:
            findings.append({"severity": "error", "code": "relation_id", "detail": f"missing/duplicate relation id {rid!r}"})
        ids.add(rid)
        if r.get("type") not in known_types:
            findings.append({"severity": "error", "code": "relation_type", "detail": f"relation {rid} type {r.get('type')!r} not in symbols.json"})
        if r.get("from") not in ids or r.get("to") not in ids:
            findings.append({"severity": "error", "code": "dangling_endpoint", "detail": f"relation {rid} has a missing or duplicated entity endpoint"})
        else:
            by_id = {str(e.get("id")): e for e in model["entities"] if isinstance(e, dict)}
            if figure_type == "graphical_abstract" and by_id[r["from"]].get("panel") != by_id[r["to"]].get("panel"):
                findings.append({"severity": "error", "code": "cross_panel_edge",
                                 "detail": f"relation {rid} crosses panels; keep scientific semantics inside a source-backed panel"})
            if r["from"] == r["to"]:
                findings.append({"severity": "error", "code": "self_loop", "detail": rid})
        if r.get("direction") not in ("A_to_B", "B_to_A", "both", "unknown"):
            findings.append({"severity": "error", "code": "direction", "detail": f"relation {rid} direction {r.get('direction')!r} is invalid"})
        valid_evidence(findings, r, "relation_no_evidence", f"relation {rid} has no verbatim evidence quote")
    if isinstance(chart, dict):
        if figure_type == "graphical_abstract" and chart.get("panel") != "results":
            findings.append({"severity": "error", "code": "chart_panel", "detail": "chart.panel must be 'results'"})
        encoding = chart.get("encoding", "bar")
        if encoding not in CHART_ENCODINGS:
            findings.append({"severity": "error", "code": "chart_encoding",
                             "detail": f"chart.encoding {encoding!r} must be one of bar, color_ramp, line, scatter"})
            encoding = "bar"  # keep validating the remaining fields with the safe default
        domain = chart.get("domain")
        if encoding == "bar":
            valid_domain = (isinstance(domain, list) and len(domain) == 2
                            and all(is_number(v) for v in domain)
                            and domain[0] < domain[1] and domain[0] <= 0 <= domain[1])
            if not valid_domain:
                findings.append({"severity": "error", "code": "chart_domain",
                                 "detail": "bar-length encoding needs a finite increasing domain containing zero"})
        else:
            valid_domain = (isinstance(domain, list) and len(domain) == 2
                            and all(is_number(v) for v in domain)
                            and domain[0] < domain[1])
            if not valid_domain:
                findings.append({"severity": "error", "code": "chart_domain",
                                 "detail": f"{encoding} encoding needs a finite increasing domain"})
        ramp = chart.get("ramp")
        ramp_ok = False
        if encoding == "color_ramp":
            if not isinstance(ramp, dict):
                findings.append({"severity": "error", "code": "chart_ramp_missing",
                                 "detail": "colour-ramp encoding needs chart.ramp with #RRGGBB from/to"})
            else:
                ramp_ok = all(HEX_RE.fullmatch(str(ramp.get(key) or "")) for key in ("from", "to"))
                for key in ("from", "to"):
                    if not HEX_RE.fullmatch(str(ramp.get(key) or "")):
                        findings.append({"severity": "error", "code": "chart_ramp_colour",
                                         "detail": f"chart.ramp.{key} must be #RRGGBB"})
        if not str(chart.get("unit") or "").strip():
            findings.append({"severity": "error", "code": "chart_unit", "detail": "chart.unit is required; use the actual source unit"})
        if not FORMAT_RE.fullmatch(str(chart.get("value_format") or "")):
            findings.append({"severity": "error", "code": "value_format", "detail": "value_format must look like '{:.2f}' or '{:.3g}' (max 60 digits)"})
        series_limit = 4 if encoding == "color_ramp" else (8 if encoding in ("line", "scatter") else 3)
        if len(chart_series) > series_limit:
            detail = ("at most four source-backed points fit the single-page colour ramp"
                      if encoding == "color_ramp" else
                      ("at most eight source-backed points fit a single-page line/scatter chart"
                       if encoding in ("line", "scatter") else
                       "at most three source-backed series fit the single-page chart"))
            findings.append({"severity": "error", "code": "too_many_series", "detail": detail})
        series_seen = set()
        for index, s in enumerate(chart_series):
            if not isinstance(s, dict):
                findings.append({"severity": "error", "code": "invalid_series", "detail": f"series[{index}] must be an object"})
                continue
            label, sid = s.get("label"), s.get("id")
            if not sid or not label or sid in series_seen:
                findings.append({"severity": "error", "code": "series_identity", "detail": f"series id/label missing or duplicated: {sid!r}"})
            series_seen.add(sid)
            if not is_number(s.get("value")):
                findings.append({"severity": "error", "code": "missing_numeric_value", "detail": f"series {sid} must have an actual finite numeric value; null is not zero"})
            elif valid_domain and not domain[0] <= s["value"] <= domain[1]:
                findings.append({"severity": "error", "code": "value_out_of_domain", "detail": f"series {sid} value {s['value']} outside chart domain {domain}"})
            if encoding == "bar":
                if not HEX_RE.fullmatch(str(s.get("color") or "")):
                    findings.append({"severity": "error", "code": "series_colour", "detail": f"series {sid} needs a fixed #RRGGBB colour used by both bar and legend"})
            elif encoding in ("line", "scatter"):
                if not HEX_RE.fullmatch(str(s.get("color") or "")):
                    findings.append({"severity": "error", "code": "series_colour", "detail": f"series {sid} needs a fixed #RRGGBB colour used by both the mark and legend"})
            else:
                declared = s.get("color")
                if declared:
                    if not HEX_RE.fullmatch(str(declared)):
                        findings.append({"severity": "error", "code": "series_colour",
                                         "detail": f"series {sid} colour must be #RRGGBB when declared"})
                    elif ramp_ok and valid_domain and is_number(s.get("value")):
                        expected = ramp_colour(s["value"], ramp, domain)
                        delta = colour_distance(declared, expected)
                        if delta > 3:
                            findings.append({"severity": "error", "code": "series_colour_mismatch",
                                             "detail": f"series {sid} colour {declared} is {delta}/255 away from the ramp interpolation {expected} at value {s['value']}; the legend colour must follow the value"})
            valid_evidence(findings, s, "series_no_evidence", f"series {sid} has no independent numerical source quote")
    return findings


def report(model, symbols=None):
    findings = check_abstract(model, symbols)
    return {
        "status": "errors" if any(f["severity"] == "error" for f in findings)
                  else ("warnings" if findings else "pass"),
        "model": {"title": model.get("title"), "panels": len(model.get("panels", [])),
                  "entities": len(model.get("entities", [])),
                  "relations": len(model.get("relations", [])),
                  "series": len((model.get("chart") or {}).get("series", []))},
        "findings": findings,
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Check a source-bound four-panel graphical abstract model")
    ap.add_argument("model")
    ap.add_argument("--out")
    args = ap.parse_args()
    try:
        payload = report(load_abstract(args.model))
        code = 0 if payload["status"] != "errors" else 1
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        payload = {"status": "errors", "findings": [{"severity": "error", "code": "input_unreadable", "detail": str(exc)}]}
        code = 2
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    raise SystemExit(code)
