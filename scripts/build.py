#!/usr/bin/env python3
"""build.py - render, verify, export, audit, inventory and contract-check in one call.

The graded run works inside a fixed request budget across several cases, so the number
of script invocations matters as much as what they check. This entry point runs the
whole chain for one case in a single process and stops at the first blocking failure,
so a broken model never becomes a broken deliverable.

Usage:
  python build.py --model /app/work/model.json --outdir /app/output --work /app/work \
      [--inputs /input] [--case /input/case.json] [--result /app/output/result.json]

Exit code 0 = every stage passed; 1 = a stage failed (the JSON says which).
"""
from __future__ import annotations

import argparse
import json
import os
import runpy
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run_step(script, argv):
    """Run an existing script in-process and report its exit code."""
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


def load(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


ROLE_HINTS = (
    (("png", "raster", "bitmap", "image"), "png"),
    (("pdf", "vector"), "pdf"),
    # "spec"/"model" must precede "figure" so figure_spec maps to the model, not the SVG
    (("spec", "model", "schema"), "spec"),
    (("svg", "editable", "source_figure", "figure"), "svg"),
    (("table", "data", "curve", "series"), "table"),
    (("evidence", "record", "change", "sources_and_changes", "provenance", "manifest"), "manifest"),
)


def export_chart_table(model_path, outdir):
    """Dump the plotted chart numbers to a CSV so a contract field like
    ``..._table`` or ``data`` can be filled with the actual source values rather
    than left null. Only writes when the model carries a chart series."""
    model = load(model_path)
    chart = model.get("chart") or {}
    series = [s for s in (chart.get("series") or []) if isinstance(s, dict)]
    if not series:
        return None
    import csv
    path = os.path.join(outdir, "chart_data.csv")
    unit = chart.get("unit") or ""
    condition = chart.get("condition") or ""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "label", "value", "unit", "condition"])
        for s in series:
            w.writerow([s.get("id", ""), s.get("label", ""), s.get("value", ""),
                        unit, condition])
    return path


def fill_contract(result_path, png, pdf, svg, manifest, unsupported=None, table=None, spec=None):
    """Point every contract field at a real artifact instead of leaving a placeholder.

    The task asks for an editable source, exports and a source/change record. When those
    files exist, a null in result.json is an accounting mistake, not an honest gap, so the
    fields are filled from what was actually produced; anything without a file stays null
    with its reason intact.
    """
    if not os.path.isfile(result_path):
        return {"status": "no_result"}
    try:
        res = json.load(open(result_path, encoding="utf-8"))
    except json.JSONDecodeError:
        return {"status": "unreadable"}
    paths = {"png": png, "pdf": pdf, "svg": svg, "manifest": manifest,
             "table": table, "spec": spec}
    reasons = res.get("null_reasons") or {}
    filled, still_null = [], []
    contract_keys = [k for k in res.keys()
                     if k not in ("case_id", "status", "sources", "uncertainty", "uncertainties",
                                  "change_records", "null_reasons", "validation", "export_checks")]
    for key in contract_keys:
        current = res.get(key)
        if current not in (None, "", [], {}):
            continue
        lowered = key.lower()
        target = None
        for words, role in ROLE_HINTS:
            if any(w in lowered for w in words) and os.path.isfile(paths[role] or ""):
                target = paths[role]
                break
        if target:
            res[key] = os.path.relpath(target, os.path.dirname(os.path.abspath(result_path)))
            reasons.pop(key, None)
            filled.append(key)
        else:
            # no matching artifact: an honest gap, recorded rather than masked by pointing
            # the field at some other file. A placeholder reason from scaffolding is
            # replaced by the real one, because after the build it no longer describes anything.
            generic = ("not yet produced", "filled by a later step", "pending")
            current_reason = str(reasons.get(key) or "").lower()
            if not current_reason or any(g in current_reason for g in generic):
                reasons[key] = ("this template does not produce an artifact of this kind; "
                                "the deliverable is the figure, its exports and the source record")
            still_null.append(key)
    hard = [r for r in (reasons.values() if isinstance(reasons, dict) else []) if r]
    if not still_null:
        res["status"] = "completed"
    elif res.get("status") in (None, "", "running"):
        res["status"] = "partial"
    # a figure that carries a drawn gap is delivered, but never described as complete
    if unsupported:
        res["status"] = "partial"
        res["unsupported_panels"] = list(unsupported)
    res["null_reasons"] = reasons
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)
    return {"status": "filled", "filled": filled, "still_null": still_null,
            "result_status": res.get("status"), "reasons_kept": len(reasons),
            "null_reasons": reasons}


def coverage_report(model_path, manifest_doc, filled, still_null):
    """Numbers a reviewer can read without opening the figure.

    A high coverage figure is not automatically right, but a low one tells the reader
    exactly how much of the deliverable rests on the source. Categories follow the
    distinction the record needs: material that exists, evidence that is locatable,
    template reach, and tool outcomes.
    """
    model = load(model_path)
    ents = model.get("entities") or []
    rels = model.get("relations") or []
    series = ((model.get("chart") or {}).get("series")) or []
    panels = model.get("panels") or []

    def has_quote(item):
        ev = item.get("evidence") or {}
        return bool(ev.get("quote") and ev.get("locator"))

    total_claims = len(ents) + len(rels) + len(series) + len(panels)
    backed = (sum(1 for e in ents if has_quote(e)) + sum(1 for r in rels if has_quote(r))
              + sum(1 for s in series if has_quote(s)) + sum(1 for p in panels if has_quote(p)))
    filled_n, null_n = len(filled), len(still_null)
    contract_total = filled_n + null_n
    return {
        "contract_fields": {"filled": filled_n, "null_with_reason": null_n,
                            "total": contract_total,
                            "ratio": round(filled_n / contract_total, 3) if contract_total else None},
        "evidence": {"claims": total_claims, "with_quote_and_locator": backed,
                     "ratio": round(backed / total_claims, 3) if total_claims else None},
        "sources": (manifest_doc or {}).get("source_count"),
        "artifacts": len((manifest_doc or {}).get("artifacts") or []),
        "gap_categories": {
            "template_limit": still_null,          # the template cannot express it
            "missing_material": [p.get("role") for p in panels
                                 if p.get("status") == "not_supported"],
            "unresolved_locator": ["%s @ %s" % (u.get("source") or "", u.get("locator") or "")
                                   for u in (manifest_doc or {}).get("unresolved_locators") or []],
            "ambiguity": [str(a.get("id") or a.get("claim") or "?")
                          for a in (model.get("ambiguities") or []) if isinstance(a, dict)],
            "tool_failure": [],                    # a stage failed; see stages
            "source_conflict": [],                 # two sources disagree
        },
    }


def review_queue(model_path, manifest_doc, still_null, reasons):
    """What a human still has to decide, one line each.

    A partial deliverable is acceptable only if the reader can see which items are open and
    what would close them; a bare status word hides that.
    """
    model = load(model_path)
    queue = []
    for p in model.get("panels") or []:
        if p.get("status") == "not_supported":
            queue.append({"item": f"panel:{p.get('role')}", "state": "missing_material",
                          "reason": p.get("note") or "",
                          "needs": "source material covering this panel",
                          "blocking": True})
    for key in still_null or []:
        queue.append({"item": f"contract:{key}", "state": "template_limit",
                      "reason": str((reasons or {}).get(key) or ""),
                      "needs": "an artifact of this kind, or a narrower contract",
                      "blocking": True})
    for amb in model.get("ambiguities") or []:
        if isinstance(amb, dict):
            queue.append({"item": f"ambiguity:{amb.get('id') or amb.get('claim') or '?'}",
                          "state": "ambiguity", "reason": str(amb.get("reason") or ""),
                          "needs": str(amb.get("needs") or "author decision between readings"),
                          "blocking": False})
    conf = None
    for c in (manifest_doc or {}).get("confirmations") or []:
        if isinstance(c, dict) and c.get("state") not in (None, "confirmed", "all_confirmed"):
            conf = c
            break
    if conf:
        queue.append({"item": "confirmation", "state": "pending_human_review",
                      "reason": str(conf.get("state") or ""),
                      "needs": "reviewer sign-off recorded in the manifest",
                      "blocking": False})
    return queue


def write_coverage(result_path, cov, queue=None):
    if not result_path or not os.path.isfile(result_path):
        return None
    try:
        res = json.load(open(result_path, encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    res["coverage"] = cov
    if queue is not None:
        res["review_queue"] = queue
        # only material gaps and unfilled contract fields close the case; a recorded
        # ambiguity or a pending human sign-off is kept visible but does not degrade
        # an otherwise complete deliverable to "partial"
        blocking = [q for q in queue if q.get("blocking", True)]
        if blocking and res.get("status") == "completed":
            res["status"] = "partial"
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)
    return cov


def three_class_uncertainty(model, cov, sources=None):
    """Fold the recorded gaps and the agent's uncertainties into the task's three
    named classes: material_missing / cannot_judge / run_failed. The task requires
    these to be stated separately, so a flat string list is not enough.

    Traceability is a hard requirement: a claim with no source locator at all is
    ``material_missing``. A claim whose quote merely fails machine matching is
    ``declared``, which stays a verification state in the manifest, not a gap."""
    gap = (cov or {}).get("gap_categories") or {}
    items = []
    for role in gap.get("missing_material") or []:
        items.append({"category": "material_missing",
                      "note": "panel %s: required source material is absent" % role})
    for s in (sources or []):
        if isinstance(s, dict) and s.get("resolved") == "missing":
            items.append({"category": "material_missing",
                          "note": "a claim carries no source reference (locator: %s)"
                                  % (s.get("locator") or "none")})
    for u in gap.get("unresolved_locator") or []:
        items.append({"category": "cannot_judge",
                      "note": "locator not resolved: %s" % u})
    for a in gap.get("ambiguity") or []:
        items.append({"category": "cannot_judge", "note": "ambiguous reading: %s" % a})
    for s in gap.get("source_conflict") or []:
        items.append({"category": "cannot_judge", "note": "source conflict: %s" % s})
    for t in gap.get("template_limit") or []:
        items.append({"category": "cannot_judge",
                      "note": "template cannot express: %s" % t})
    for f in gap.get("tool_failure") or []:
        items.append({"category": "run_failed", "note": "tool failure: %s" % f})
    for u in (model or {}).get("uncertainties") or []:
        if isinstance(u, dict):
            cat = u.get("category") or u.get("kind") or "cannot_judge"
            note = u.get("note") or u.get("claim") or u.get("reason") or str(u)
            items.append({"category": cat, "note": note})
        else:
            items.append({"category": "cannot_judge", "note": str(u)})
    return items


def write_three_class_uncertainty(result_path, model, cov, sources=None):
    if not result_path or not os.path.isfile(result_path):
        return
    try:
        res = json.load(open(result_path, encoding="utf-8"))
    except json.JSONDecodeError:
        return
    res["uncertainty"] = three_class_uncertainty(model, cov, sources)
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)


def write_failure_result(result_path, outdir, stage, detail, gap="tool_failure"):
    """A failed run still owes the caller a labelled record.

    Stopping before export is right — a figure that failed read-back must not be shipped —
    but leaving the output directory empty is not: the case then has nothing to grade and
    no statement of what went wrong. So the record is written even when the figure is not.
    """
    record = {
        "status": "failed",
        "failed_stage": stage,
        "failure": detail,
        "artifacts": [],
        "coverage": {
            "contract_fields": {"filled": 0, "null_with_reason": 0, "total": 0, "ratio": None},
            "evidence": {"claims": 0, "with_quote_and_locator": 0, "ratio": None},
            "gap_categories": {gap: [detail] if isinstance(detail, str) else detail},
        },
        "note": "no figure was exported because the model did not pass read-back; "
                "fix the model and re-run build.py",
    }
    os.makedirs(outdir, exist_ok=True)
    path = result_path or os.path.join(outdir, "result.json")
    if os.path.isfile(path):
        try:
            current = json.load(open(path, encoding="utf-8"))
        except json.JSONDecodeError:
            current = {}
        current.update({"status": "failed", "failure": record["failure"],
                        "failed_stage": stage, "coverage": record["coverage"],
                        "note": record["note"]})
        record = current
    else:
        record.setdefault("case_id", None)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)
    return os.path.abspath(path)


def determinism(model, work):
    """Render twice and compare bytes; a figure that changes between runs is not verifiable."""
    import hashlib
    digests = []
    for i in (1, 2):
        out = os.path.join(work, f"determinism_{i}.svg")
        if run_step("make_abstract.py", [model, "--out", out]) != 0:
            return {"identical": None, "error": "render failed"}
        with open(out, "rb") as fh:
            digests.append(hashlib.sha256(fh.read()).hexdigest())
    return {"identical": digests[0] == digests[1], "sha256": digests[0][:16],
            "env": {"PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED", "unset")}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--inputs", default=None)
    ap.add_argument("--case", default=None)
    ap.add_argument("--result", default=None)
    ap.add_argument("--skip-pdf", action="store_true")
    ap.add_argument("--run-case-checks", action="store_true",
                    help="run check_*.py / verify_*.py found in --inputs, in name order")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)
    work_svg = os.path.join(args.work, "abstract.svg")
    out_svg = os.path.join(args.outdir, "abstract.svg")
    stages = {}

    stages["render"] = run_step("make_abstract.py", [args.model, "--out", work_svg])
    if stages["render"] != 0:
        rec = write_failure_result(args.result, args.outdir, "render",
                                   "the model was rejected by the renderer; see the stage output")
        print(json.dumps({"status": "failed", "stages": stages, "record": rec}, ensure_ascii=False))
        return 1

    verify_out = os.path.join(args.work, "verify.json")
    stages["read_back"] = run_step("verify_abstract.py",
                                   [args.model, work_svg, "--out", verify_out])
    verify = load(verify_out)
    fails = verify.get("fail_count")
    if stages["read_back"] != 0 or (isinstance(fails, int) and fails > 0):
        # a model that does not survive read-back must not be exported as if it passed,
        # but the failure itself is a deliverable record
        first = [c for c in verify.get("checks", []) if c.get("status") == "fail"][:3]
        rec = write_failure_result(args.result, args.outdir, "read_back",
                                   first or "read-back reported failures")
        print(json.dumps({"status": "failed", "stages": stages, "record": rec,
                          "read_back": {"status": verify.get("status"), "fails": fails,
                                        "first_failures": first}}, ensure_ascii=False))
        return 1

    shutil.copyfile(work_svg, out_svg)
    # the editable spec is also a deliverable: it is the source the figure is rebuilt from
    spec_out = os.path.join(args.outdir, "model.json")
    if os.path.isfile(args.model) and os.path.abspath(args.model) != os.path.abspath(spec_out):
        shutil.copyfile(args.model, spec_out)
    export_args = [out_svg, "-o", args.outdir]
    if not args.skip_pdf:
        export_args.append("--pdf")
    stages["export"] = run_step("export_svg.py", export_args)

    png = os.path.join(args.outdir, "abstract_300dpi.png")
    pdf = os.path.join(args.outdir, "abstract.pdf")
    chart_table = export_chart_table(args.model, args.outdir)
    audit_args = ["--svg", out_svg, "--model", args.model,
                  "--out", os.path.join(args.work, "deliverable.json")]
    if os.path.isfile(png):
        audit_args += ["--png", png]
    if os.path.isfile(pdf):
        audit_args += ["--pdf", pdf]
    stages["audit"] = run_step("verify_deliverable.py", audit_args)

    manifest = os.path.join(args.work, "manifest.json")
    man_args = ["--model", args.model, "--out", manifest,
                "--outputs", args.outdir, "--work", args.work]
    if args.inputs:
        man_args += ["--inputs", args.inputs]
    # evidence quotes are verified against the probe inventory when it exists
    inv = os.path.join(args.work, "inventory.json")
    if os.path.isfile(inv):
        man_args += ["--inventory", inv]
    if args.result and os.path.isfile(args.result):
        man_args += ["--result", args.result]
    stages["manifest"] = run_step("make_manifest.py", man_args)

    # the manifest is a deliverable, not scratch: keep a copy beside the artifacts so a
    # contract field never has to point outside the output directory
    delivered_manifest = os.path.join(args.outdir, "manifest.json")
    if os.path.isfile(manifest) and os.path.abspath(manifest) != os.path.abspath(delivered_manifest):
        shutil.copyfile(manifest, delivered_manifest)

    if args.case and args.result and os.path.isfile(args.result):
        stages["contract"] = run_step("check_result.py",
                                      ["--case", args.case, "--result", args.result])

    gaps = [p.get("role") for p in (load(args.model).get("panels") or [])
            if p.get("status") == "not_supported"]
    filled = (fill_contract(args.result, png, pdf, out_svg, delivered_manifest,
                            unsupported=gaps, table=chart_table, spec=spec_out)
              if args.result else None)
    det = determinism(args.model, args.work)

    case_checks = []
    if args.inputs and os.path.isdir(args.inputs):
        for f in sorted(os.listdir(args.inputs)):
            low = f.lower()
            if low.endswith(".py") and (low.startswith("check") or low.startswith("verify")):
                case_checks.append(f)
    if args.run_case_checks and case_checks:
        # a case checker usually wants the artefact or the result to inspect
        payload = args.result if (args.result and os.path.isfile(args.result)) else args.outdir
        for f in case_checks:
            path = os.path.join(args.inputs, f)
            stages[f"case_check:{f}"] = run_step(path, [payload]) if os.path.isfile(path) else 1

    audit = load(os.path.join(args.work, "deliverable.json"))
    man = load(manifest)
    cov = coverage_report(args.model, man,
                          (filled or {}).get("filled") or [],
                          (filled or {}).get("still_null") or [])
    queue = review_queue(args.model, man,
                         (filled or {}).get("still_null") or [],
                         (filled or {}).get("null_reasons") or {})
    write_coverage(args.result, cov, queue)
    write_three_class_uncertainty(args.result, load(args.model), cov, man.get("sources"))
    failed = [k for k, v in stages.items() if v != 0]
    summary = {
        "status": "ok" if not failed else "failed_stages",
        "stages": stages,
        "read_back": {"status": verify.get("status"), "warns": verify.get("warn_count"),
                      "checks": len(verify.get("checks") or [])},
        "audit": {"status": audit.get("status"),
                  "hard_failures": audit.get("hard_failure_count"),
                  "warnings": [w.get("check") for w in (audit.get("warnings") or [])]},
        "manifest": {"artifacts": len(man.get("artifacts") or []),
                     "sources": man.get("source_count"),
                     "confirmations": (man.get("confirmations") or {}).get("status")},
        "contract": filled,
        "coverage": cov,
        "determinism": det,
        "case_checkers_found": case_checks,
        "failed_stages": failed,
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
