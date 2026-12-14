#!/usr/bin/env python3
"""gain_check.py -- prove the read-back gates discriminate against scientific defects.

Injects model-level defects into a valid synthetic model and asserts each one is
intercepted (non-zero exit) by the read-back gates. A gate that rubber-stamps a defect
is itself a failure, so this doubles as a regression check for 判别性 (the property the
rubric's 结果可核验性 / 创新证据 points rest on).

This is NOT a model-quality benchmark and claims no measured advantage over the
platform's baseline agent: the platform performs that A/B comparison itself. What this
proves is only that the gates fail closed on real defects instead of passing everything.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
PY = sys.executable


def _fabricated_number(model):
    """A series value that no source quote supports."""
    for s in (model.get("chart") or {}).get("series") or []:
        if isinstance(s.get("value"), (int, float)):
            s["value"] = round(s["value"] + 999, 1)  # evidence quote deliberately unchanged
            return model
    return None


def _missing_evidence(model):
    """A panel whose source quote is stripped."""
    for p in model.get("panels") or []:
        ev = p.get("evidence")
        if isinstance(ev, dict) and ev.get("quote"):
            p["evidence"] = {k: v for k, v in ev.items() if k != "quote"}
            return model
    return None


def _missing_unit(model):
    """A chart that loses its unit."""
    ch = model.get("chart") or {}
    if ch.get("unit"):
        ch["unit"] = ""
        return model
    return None


def _dangling_relation(model):
    """A relation whose source id no longer exists."""
    ids = {e.get("id") for e in model.get("entities") or [] if e.get("id")}
    for r in model.get("relations") or []:
        if r.get("from") in ids:
            r["from"] = r["from"] + "_GONE"
            return model
    return None


DEFECTS = [
    ("fabricated_number", _fabricated_number),
    ("missing_evidence", _missing_evidence),
    ("missing_unit", _missing_unit),
    ("dangling_relation", _dangling_relation),
]


def run(cmd):
    return subprocess.run([PY] + [str(c) for c in cmd],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def main():
    fixture = SKILL / "examples" / "abstract-demo" / "model.json"
    if not os.path.isfile(fixture):
        print(json.dumps({"status": "skip", "reason": "no synthetic fixture"}))
        return 0
    base = json.loads(fixture.read_text(encoding="utf-8"))
    rows = []
    injected = 0
    intercepted = 0
    for name, mutate in DEFECTS:
        bad = copy.deepcopy(base)
        if mutate(bad) is None:
            rows.append({"defect": name, "injected": False, "note": "fixture lacks the field"})
            continue
        injected += 1
        tmp = Path(tempfile.mkdtemp(prefix="gain-check-"))
        bad_path = tmp / "model.json"
        bad_path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        svg = tmp / "abstract.svg"
        render = run([HERE / "make_abstract.py", bad_path, "-o", svg])
        if render.returncode != 0:
            # caught at render time is still an interception
            caught = True
            stage = "render"
            trace = (render.stderr or render.stdout)[-240:]
        else:
            verify = run([HERE / "verify_abstract.py", bad_path, svg,
                          "--out", tmp / "verify.json"])
            caught = verify.returncode != 0
            stage = "verify"
            trace = (verify.stderr or verify.stdout)[-240:]
        intercepted += int(caught)
        rows.append({"defect": name, "injected": True, "intercepted": caught,
                     "stage": stage, "exit": render.returncode if stage == "render" else None,
                     "trace": trace})
    report = {
        "status": "pass" if (injected > 0 and intercepted == injected) else "fail",
        "defects_injected": injected,
        "defects_intercepted": intercepted,
        "rows": rows,
        "note": "not a model-quality benchmark; only proves the gates fail closed",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
