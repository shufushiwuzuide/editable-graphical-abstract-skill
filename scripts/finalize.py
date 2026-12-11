#!/usr/bin/env python3
"""finalize.py - one call for the three closing steps.

The graded run has a fixed request and time budget, so three separate invocations for
audit, inventory and contract cost more than the work they do. This wrapper runs the
same three checks in one process and prints a single verdict. Nothing is relaxed: each
step still writes its own report and still fails on the same predicates.

Usage:
  python finalize.py --model /app/work/model.json --svg /app/output/abstract.svg \
      --png /app/output/abstract_300dpi.png --pdf /app/output/abstract.pdf \
      --outputs /app/output --work /app/work --inputs /input \
      --result /app/output/result.json --case /input/case.json
"""
from __future__ import annotations

import argparse
import json
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run_step(script, argv):
    """Run one existing script as if from the shell, and keep its exit code."""
    path = os.path.join(HERE, script)
    old = sys.argv[:]
    sys.argv = [path] + argv
    try:
        runpy.run_path(path, run_name="__main__")
        return 0
    except SystemExit as e:
        return int(e.code or 0)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"step": script, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return 1
    finally:
        sys.argv = old


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--svg", required=True)
    ap.add_argument("--png", default=None)
    ap.add_argument("--pdf", default=None)
    ap.add_argument("--outputs", default=None)
    ap.add_argument("--work", default=None)
    ap.add_argument("--inputs", default=None)
    ap.add_argument("--result", default=None)
    ap.add_argument("--case", default=None)
    ap.add_argument("--confirm", default=None)
    args = ap.parse_args()

    work = args.work or os.path.dirname(os.path.abspath(args.model))
    steps = {}

    audit_args = ["--svg", args.svg, "--model", args.model,
                  "--out", os.path.join(work, "deliverable.json")]
    if args.png:
        audit_args += ["--png", args.png]
    if args.pdf:
        audit_args += ["--pdf", args.pdf]
    steps["deliverable_audit"] = run_step("verify_deliverable.py", audit_args)

    manifest = os.path.join(work, "manifest.json")
    manifest_args = ["--model", args.model, "--out", manifest]
    if args.outputs:
        manifest_args += ["--outputs", args.outputs]
    if args.work:
        manifest_args += ["--work", args.work]
    if args.inputs:
        manifest_args += ["--inputs", args.inputs]
    if args.result:
        manifest_args += ["--result", args.result]
    if args.confirm:
        manifest_args += ["--confirm", args.confirm]
    steps["manifest"] = run_step("make_manifest.py", manifest_args)

    if args.case and args.result:
        steps["contract"] = run_step("check_result.py",
                                     ["--case", args.case, "--result", args.result])

    summary = {"steps": steps, "work": os.path.abspath(work)}
    for name in ("manifest.json", "deliverable.json"):
        p = os.path.join(work, name)
        if os.path.isfile(p):
            try:
                d = json.load(open(p, encoding="utf-8"))
            except json.JSONDecodeError:
                summary[name] = {"status": "unreadable"}
                continue
            summary[name] = {
                "status": d.get("status"),
                "hard_failures": d.get("hard_failure_count", d.get("check_failures")),
                "warnings": [w.get("check") if isinstance(w, dict) else w
                             for w in (d.get("warnings") or [])][:8],
                "confirmations": (d.get("confirmations") or {}).get("status")
                if isinstance(d.get("confirmations"), dict) else None,
                "artifacts": len(d.get("artifacts") or []) or None,
            }
    failed = [k for k, v in steps.items() if v != 0]
    summary["status"] = "ok" if not failed else "failed_steps"
    summary["failed_steps"] = failed
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
