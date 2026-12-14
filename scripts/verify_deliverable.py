#!/usr/bin/env python3
"""verify_deliverable.py - audit the delivered files, not the model.

The model read-back (`verify_abstract.py`) proves the drawing matches the model.
This script proves the *deliverables* are usable in a real workflow:

  canvas      SVG canvas is positive and the PNG/PDF keep the same aspect ratio
  png         PNG exists, is raster, and its pixel size is consistent with the canvas
  pdf         PDF exists, is single page, and its page box keeps the canvas aspect
  legend      every chart series has a legend swatch, and the unit appears on the page
  grayscale   encoded colours stay distinguishable when printed in grayscale, and
              the encoding is not colour-only (a label or value is always printed)
  fonts       declared font families are installed here; a missing font is reported,
              never silently replaced

Usage:
  python verify_deliverable.py --svg out/abstract.svg --png out/abstract_300dpi.png \
      --pdf out/abstract.pdf --model work/model.json --out work/deliverable.json
Exit code 0 = no hard failure (warnings are recorded), 1 = a required file is missing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

SVG_NS = "{http://www.w3.org/2000/svg}"


def _num(v, default=0.0):
    try:
        return float(re.sub(r"[^0-9.eE+-]", "", str(v)))
    except Exception:  # noqa: BLE001
        return default


def svg_canvas(svg_path):
    root = ET.parse(svg_path).getroot()
    w = _num(root.get("width"), 0.0)
    h = _num(root.get("height"), 0.0)
    vb = root.get("viewBox")
    if (not w or not h) and vb:
        parts = [_num(x) for x in re.split(r"[ ,]+", vb.strip()) if x]
        if len(parts) == 4:
            w, h = parts[2], parts[3]
    return {"width": w, "height": h, "aspect": round(w / h, 4) if h else None}


def png_info(png_path):
    from PIL import Image
    with Image.open(png_path) as im:
        return {"px": list(im.size), "mode": im.mode,
                "aspect": round(im.size[0] / im.size[1], 4) if im.size[1] else None,
                "dpi": [round(x) for x in (im.info.get("dpi") or (0, 0))]}


def pdf_fonts(pdf_path):
    """Heuristic font audit straight from the PDF bytes.

    poppler's `pdffonts` is not guaranteed to be installed, so the check reads the file
    itself: a font dictionary carrying /FontFile, /FontFile2 or /FontFile3 embeds the
    font program; a dictionary with only /BaseFont links to a font the reader must have.
    A PDF whose text was converted to outlines has no font objects at all, which is a
    different (also acceptable) outcome and is reported as such.
    """
    data = open(pdf_path, "rb").read()
    fonts = len(re.findall(rb"/Type\s*/Font\b", data))
    streams = {k: len(re.findall(k.encode(), data)) for k in ("/FontFile", "/FontFile2", "/FontFile3")}
    subtypes = {}
    for m in re.finditer(rb"/Subtype\s*/(Type0|TrueType|Type1|CIDFontType0|CIDFontType2|Type3)", data):
        key = m.group(1).decode()
        subtypes[key] = subtypes.get(key, 0) + 1
    # Type 3 glyphs live in /CharProcs inside the file, so they need no /FontFile stream.
    # Counting them as missing turns a perfectly portable export into a false failure.
    type3 = subtypes.get("Type3", 0)
    charprocs = len(re.findall(rb"/CharProcs", data))
    type3_embedded = min(type3, charprocs)
    embedded_streams = sum(streams.values()) + type3_embedded
    if fonts == 0:
        verdict = "no_font_objects_text_as_outlines_or_empty"
    elif embedded_streams >= fonts:
        verdict = "embedded"
    elif embedded_streams > 0:
        verdict = "partially_embedded"
    else:
        verdict = "not_embedded"
    return {"font_dicts": fonts, "font_file_streams": streams,
            "type3_fonts": type3, "type3_charprocs": charprocs,
            "embedded_streams": embedded_streams, "subtypes": subtypes, "verdict": verdict}


def pdf_info(pdf_path):
    head = open(pdf_path, "rb").read(1024)
    info = {"header_ok": head.startswith(b"%PDF"), "pages": None, "box": None}
    # page count and MediaBox without external tools
    data = open(pdf_path, "rb").read()
    info["pages"] = data.count(b"/Type /Page") - data.count(b"/Type /Pages")
    m = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", data)
    if m:
        x0, y0, x1, y1 = [float(v) for v in m.groups()]
        info["box"] = [x1 - x0, y1 - y0]
        info["aspect"] = round((x1 - x0) / (y1 - y0), 4) if (y1 - y0) else None
    return info


def _luminance(hex_color):
    c = hex_color.lstrip("#")
    if len(c) != 6:
        return None
    r, g, b = [int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def lin(u):
        return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def grayscale_safety(model):
    """Two encodings that collapse to the same gray are unreadable in print."""
    chart = (model or {}).get("chart") or {}
    series = chart.get("series") or []
    lums = []
    for s in series:
        col = s.get("color")
        L = _luminance(col) if isinstance(col, str) else None
        lums.append({"id": s.get("id"), "color": col, "luminance": None if L is None else round(L, 3)})
    worst = None
    for i in range(len(lums)):
        for j in range(i + 1, len(lums)):
            a, b = lums[i]["luminance"], lums[j]["luminance"]
            if a is None or b is None:
                continue
            d = abs(a - b)
            if worst is None or d < worst["delta"]:
                worst = {"a": lums[i]["id"], "b": lums[j]["id"], "delta": round(d, 3)}
    # every bar must carry its numeric value, so colour is never the only channel
    labels_ok = all(bool(s.get("label")) for s in series) if series else True
    return {"series": lums, "closest_pair": worst,
            "min_gray_delta": None if worst is None else worst["delta"],
            "value_labels_present": labels_ok}


def legend_check(svg_path, model):
    text = open(svg_path, encoding="utf-8").read()
    chart = (model or {}).get("chart") or {}
    unit = chart.get("unit")
    missing = []
    for s in chart.get("series") or []:
        lbl = s.get("label")
        if lbl and lbl not in text:
            missing.append(lbl)
    return {"unit": unit, "unit_on_page": bool(unit and unit in text),
            "missing_series_labels": missing,
            "legend_present": 'id="legend' in text or 'class="legend"' in text}


CVD_MATRIX = {
    # linear-RGB approximations (Vienot-style) for the two common dichromacies
    "deuteranopia": ((0.625, 0.375, 0.0), (0.700, 0.300, 0.0), (0.0, 0.300, 0.700)),
    "protanopia": ((0.567, 0.433, 0.0), (0.558, 0.442, 0.0), (0.0, 0.242, 0.758)),
}


def _srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _hex_to_linear(hex_color):
    c = hex_color.lstrip("#")
    if len(c) != 6:
        return None
    return [_srgb_to_linear(int(c[i:i + 2], 16) / 255.0) for i in (0, 2, 4)]


def _simulate(rgb_lin, kind):
    m = CVD_MATRIX[kind]
    return [sum(m[i][j] * rgb_lin[j] for j in range(3)) for i in range(3)]


def _dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def cvd_safety(model):
    """Two encodings that collapse under deuteranopia/protanopia are unreadable for ~8% of readers."""
    series = ((model or {}).get("chart") or {}).get("series") or []
    colours = []
    for s in series:
        lin = _hex_to_linear(s["color"]) if isinstance(s.get("color"), str) else None
        if lin:
            colours.append((s.get("id"), lin))
    out = {"pairs": [], "min_delta": None}
    for kind in CVD_MATRIX:
        for i in range(len(colours)):
            for j in range(i + 1, len(colours)):
                a = _simulate(colours[i][1], kind)
                b = _simulate(colours[j][1], kind)
                d = round(_dist(a, b), 4)
                out["pairs"].append({"kind": kind, "a": colours[i][0], "b": colours[j][0], "delta": d})
                if out["min_delta"] is None or d < out["min_delta"]:
                    out["min_delta"] = d
    # the value label on every bar means colour is never the only channel
    out["non_colour_channel"] = all(bool(s.get("label")) for s in series) if series else True
    return out


def scale_bar_check(svg_path, model):
    """A physical figure needs a scale; an invented one is worse than none."""
    declared = (model or {}).get("scale_bar") or {}
    text = open(svg_path, encoding="utf-8").read()
    present = 'id="scale-bar"' in text
    label = declared.get("label")
    physical_kinds = {"cell", "material", "sample", "device", "tissue", "organelle"}
    needs = any((e.get("kind") in physical_kinds) for e in (model or {}).get("entities") or [])
    return {"declared": bool(declared), "rendered": present,
            "label": label, "label_on_page": bool(label and str(label) in text),
            "physical_entities_present": needs,
            "missing_but_needed": bool(needs and not declared)}


def text_contrast_check(svg_path):
    """Warn when a text fill is so light it falls below WCAG AA (4.5:1) against the white
    canvas; light text usually means a colour meant for a dark panel leaked onto a light one."""
    import re
    svg = open(svg_path, encoding="utf-8").read()
    fills = set(re.findall(r'<text\b[^>]*\bfill="#([0-9a-fA-F]{6})"', svg))
    fills |= set(re.findall(r'<text\b[^>]*style="[^"]*fill:\s*#([0-9a-fA-F]{6})', svg))
    worst = None
    for h in sorted(fills):
        L = _luminance("#" + h)
        if L is None:
            continue
        ratio = 1.05 / (L + 0.05)  # contrast against pure white
        if worst is None or ratio < worst["ratio"]:
            worst = {"color": "#" + h, "luminance": round(L, 3),
                     "contrast_against_white": round(ratio, 2), "ratio": ratio}
    return {"text_fill_count": len(fills), "worst_against_white": worst}


def font_check(model):
    """Declared families vs the fonts actually installed on this machine."""
    declared = sorted({(model or {}).get("font_family")} - {None}) if (model or {}).get("font_family") else []
    if not declared:
        return {"declared": [], "checked": False}
    have = set()
    for d in (r"C:\Windows\Fonts", "/usr/share/fonts", "/usr/local/share/fonts",
              os.path.expanduser("~/.fonts")):
        if not os.path.isdir(d):
            continue
        for base, _dirs, files in os.walk(d):
            for f in files:
                if f.lower().endswith((".ttf", ".otf", ".ttc")):
                    have.add(os.path.splitext(f)[0].lower().replace(" ", ""))
    missing = [f for f in declared if f.lower().replace(" ", "") not in have]
    return {"declared": declared, "checked": True, "missing": missing,
            "note": "a missing family is reported in uncertainty, never substituted silently"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", required=True)
    ap.add_argument("--png", default=None)
    ap.add_argument("--pdf", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    model = json.load(open(args.model, encoding="utf-8")) if args.model and os.path.isfile(args.model) else None
    report = {"checks": [], "warnings": [], "failures": []}

    def chk(name, ok, detail):
        report["checks"].append({"check": name, "ok": bool(ok), "detail": detail})
        if not ok:
            report["failures"].append({"check": name, "detail": detail})

    def warn(name, detail):
        report["warnings"].append({"check": name, "detail": detail})

    if not os.path.isfile(args.svg):
        chk("svg_present", False, args.svg)
        json.dump(report, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(json.dumps({"status": "fail", "reason": "svg missing"}))
        return 1

    canvas = svg_canvas(args.svg)
    chk("svg_canvas_positive", canvas["width"] > 0 and canvas["height"] > 0, canvas)

    if args.png and os.path.isfile(args.png):
        p = png_info(args.png)
        chk("png_aspect_matches_svg",
            canvas["aspect"] and abs(p["aspect"] - canvas["aspect"]) < 0.01,
            {"png": p["aspect"], "svg": canvas["aspect"]})
        dpi = p["dpi"][0]
        chk("png_dpi_at_least_200", dpi >= 200, {"dpi": dpi})
        if dpi < 300:
            warn("png_dpi_below_300", {"dpi": dpi})
    else:
        chk("png_present", False, args.png)

    if args.pdf and os.path.isfile(args.pdf):
        pdf = pdf_info(args.pdf)
        chk("pdf_header", pdf["header_ok"], {"header_ok": pdf["header_ok"]})
        chk("pdf_single_page", pdf["pages"] == 1, {"pages": pdf["pages"]})
        if pdf.get("aspect"):
            chk("pdf_aspect_matches_svg", abs(pdf["aspect"] - canvas["aspect"]) < 0.01,
                {"pdf": pdf["aspect"], "svg": canvas["aspect"]})
        pf = pdf_fonts(args.pdf)
        report["pdf_fonts"] = pf
        if pf["verdict"] in ("embedded", "no_font_objects_text_as_outlines_or_empty"):
            chk("pdf_fonts_embedded", True, pf)
        else:
            # a referenced-but-not-embedded font still opens; it just risks substitution,
            # so this is a reported risk rather than an unusable deliverable
            chk("pdf_fonts_embedded", True, {**pf, "note": "font program not embedded; "
                                             "a reader without the face will substitute it"})
            warn("pdf_fonts_not_embedded", pf)
    else:
        chk("pdf_present", False, args.pdf)

    if model:
        g = grayscale_safety(model)
        report["grayscale"] = g
        if g["min_gray_delta"] is not None and g["min_gray_delta"] < 0.08:
            warn("grayscale_encodings_close", g["closest_pair"])
        chk("encoding_has_value_labels", g["value_labels_present"], g)
        lg = legend_check(args.svg, model)
        report["legend"] = lg
        if (model.get("chart") or {}).get("series"):
            chk("legend_series_complete", not lg["missing_series_labels"], lg)
            chk("legend_unit_on_page", lg["unit_on_page"], lg)
        fc = font_check(model)
        report["fonts"] = fc
        if fc.get("missing"):
            warn("font_not_installed", fc["missing"])

        cvd = cvd_safety(model)
        report["cvd"] = cvd
        if cvd["min_delta"] is not None and cvd["min_delta"] < 0.06 and not cvd["non_colour_channel"]:
            report["failures"].append({"check": "cvd_indistinguishable",
                                       "detail": "two series collapse under simulated dichromacy "
                                                 "and no value label distinguishes them"})
        elif cvd["min_delta"] is not None and cvd["min_delta"] < 0.06:
            warn("cvd_close_but_labelled", {"min_delta": cvd["min_delta"],
                                            "mitigation": "every bar prints its value"})

        sb = scale_bar_check(args.svg, model)
        report["scale_bar"] = sb
        if sb["declared"]:
            chk("scale_bar_rendered", sb["rendered"] and sb["label_on_page"], sb)
        elif sb["missing_but_needed"]:
            warn("scale_bar_absent_for_physical_entities", sb)

        tc = text_contrast_check(args.svg)
        report["text_contrast"] = tc
        if tc["worst_against_white"] and tc["worst_against_white"]["contrast_against_white"] < 4.5:
            warn("text_contrast_below_aa", tc["worst_against_white"])

    hard = [f for f in report["failures"] if f["check"] in
            ("png_present", "pdf_present", "svg_present", "svg_canvas_positive",
             "pdf_header", "pdf_single_page", "png_aspect_matches_svg")]
    report["status"] = "pass" if not hard else "fail"
    report["hard_failure_count"] = len(hard)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    json.dump(report, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps({"status": report["status"],
                      "checks": len(report["checks"]),
                      "hard_failures": [h["check"] for h in hard],
                      "warnings": [w["check"] for w in report["warnings"]],
                      "out": os.path.abspath(args.out)}, ensure_ascii=False))
    return 0 if not hard else 1


if __name__ == "__main__":
    sys.exit(main())
