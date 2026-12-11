#!/usr/bin/env python3
"""End-to-end checks on marked synthetic examples; no official case assumptions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
PY = sys.executable


def run(args, expect=0):
    result = subprocess.run([PY] + [str(a) for a in args], capture_output=True, text=True)
    if result.returncode != expect:
        detail = "\n".join((result.stdout, result.stderr))[-4000:]
        raise RuntimeError(f"exit {result.returncode}, expected {expect}: {args}\n{detail}")
    return result.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--examples", default=str(SKILL / "examples"))
    ap.add_argument("--work", default=None)
    args = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="abstract-smoke-")) if args.work is None else Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    models = sorted(Path(args.examples).glob("**/model.json"))
    rows = []
    for model in models:
        case_dir = work / model.parent.name
        case_dir.mkdir(parents=True, exist_ok=True)
        steps = {}
        svg = case_dir / "abstract.svg"
        steps["model_check"] = run([HERE / "abstract_lib.py", model, "--out", case_dir / "model-check.json"])
        steps["render"] = run([HERE / "make_abstract.py", model, "-o", svg, "--report", case_dir / "render.json"])
        steps["verify"] = run([HERE / "verify_abstract.py", model, svg, "--out", case_dir / "verify.json"])
        original = svg.read_text(encoding="utf-8")
        # Deliberately corrupt only a rendered mark, not its model/data-* numeric attributes.
        from abstract_lib import PANEL_BOXES, chart_geometry, ramp_cx
        from schematic_lib import fmt_float
        loaded = json.loads(model.read_text(encoding="utf-8"))
        chart_spec = loaded["chart"]
        if chart_spec.get("encoding", "bar") == "color_ramp":
            point = chart_spec["series"][-1]
            source_cx = ramp_cx(point["value"], chart_spec["domain"], PANEL_BOXES["results"][0])
            needle = f'data-cx="{fmt_float(source_cx)}"'
            replacement = f'data-cx="{fmt_float(source_cx + 12.0)}"'
            what = "colour-ramp marker position"
        else:
            source_series = chart_spec["series"][-1]
            _, source_width, _, _ = chart_geometry(source_series, chart_spec["domain"])
            needle = f'width="{fmt_float(source_width)}" height="12"'
            replacement = f'width="{fmt_float(source_width / 2 if source_width > 0 else 42.0)}" height="12"'
            what = "source-derived rendered bar width"
        tampered = original.replace(needle, replacement, 1)
        if tampered == original:
            raise RuntimeError(f"unable to corrupt the fixture's {what}")
        bad_svg = case_dir / "tampered.svg"
        bad_svg.write_text(tampered, encoding="utf-8")
        steps["verify_fails"] = run([HERE / "verify_abstract.py", model, bad_svg,
                                     "--out", case_dir / "negative-verify.json"], expect=1)
        stable = case_dir / "stable.svg"
        run([HERE / "make_abstract.py", model, "-o", stable])
        same = hashlib.sha256(original.encode()).hexdigest() == hashlib.sha256(stable.read_text(encoding="utf-8").encode()).hexdigest()
        if not same:
            raise RuntimeError("identical model did not produce a byte-stable SVG")
        steps["stable_hash"] = 0
        steps["export"] = run([HERE / "export_svg.py", svg, "--outdir", case_dir / "out", "--dpi", "300", "--pdf"])
        rows.append({"case": model.parent.name, "steps": steps, "status": "OK"})
    if not rows:
        raise RuntimeError("no examples/*/model.json found")
    print(json.dumps({"smoke": "editable-graphical-abstract", "work": str(work), "failed": 0, "cases": rows}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
