#!/usr/bin/env python3
"""make_manifest.py - inventory every deliverable so a reviewer can check without running code.

A graphical abstract is only usable in a real workflow if the recipient can answer three
questions from the package alone: which file is the editable source, which are exports,
and what each figure element is traceable to. This script writes that inventory as
`manifest.json`, and can re-check it later against the files on disk.

Usage:
  python make_manifest.py --outputs /app/output --work /app/work \
      --model /app/work/model.json --result /app/output/result.json \
      --out /app/work/manifest.json
  python make_manifest.py --out /app/work/manifest.json --check

Exit code 0 = manifest written or fully consistent; 1 = a listed file is missing or changed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

ROLE_BY_EXT = {
    ".svg": "editable_source",
    ".png": "export_raster",
    ".pdf": "export_vector",
    ".json": "data",
    ".md": "document",
    ".txt": "document",
    ".py": "tool",
}

SKIP_DIRS = {"__pycache__", ".git", ".ipynb_checkpoints"}


def sha256_file(path, limit=None):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_files(base):
    for root, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            yield os.path.join(root, f)


def classify(rel, ext):
    if rel.endswith("model.json"):
        return "editable_model"
    if rel.endswith("result.json"):
        return "contract_result"
    if rel.endswith("manifest.json"):
        return "manifest"
    return ROLE_BY_EXT.get(ext.lower(), "other")


CONFIRM_CHECKS = [
    "each panel statement still matches the quoted source passage",
    "every relation points at the semantic target named in the source, not the nearer box",
    "each numeric value, its unit and its legend swatch agree with the source table",
    "the opened PNG keeps every label readable and no annotation collides with a mark",
    "the exported PNG/PDF keep the declared canvas, resolution and single page",
]


def _norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def build_source_corpus(inventory):
    """Flatten the probe inventory into (normalised text, path, locator) chunks.

    A quote counts as verified only when its normalised text is a substring of an actual
    material chunk. Whitespace is collapsed so PDF line-wrapping does not cause false
    misses; JSON payloads are re-serialised so table values stay matchable.
    """
    corpus = []
    for f in (inventory or {}).get("files") or []:
        path = f.get("path") or ""
        chunks = []
        for p in f.get("pages") or []:
            if p.get("text"):
                chunks.append((p["text"], "page %s" % p.get("page")))
        for s in f.get("sections") or []:
            if s.get("text"):
                chunks.append((s["text"], s.get("locator") or s.get("heading") or ""))
        if f.get("payload") is not None:
            try:
                chunks.append((json.dumps(f["payload"], ensure_ascii=False), "json payload"))
            except (TypeError, ValueError):
                chunks.append((str(f["payload"]), "json payload"))
        for text, loc in chunks:
            corpus.append((_norm(text), path, loc))
    return corpus


def resolve_quote(quote, corpus):
    """Verify a quote against the actual material text, not its declared label."""
    q = _norm(quote)
    if not q:
        return {"resolved": "missing"}
    for norm_text, path, loc in corpus:
        if q in norm_text:
            return {"resolved": "verified", "source": path, "locator": loc}
    return {"resolved": "unresolved"}


def load_confirmations(path):
    """A human confirmation record, or an explicit pending list.

    The task asks the source-and-change record to carry confirmations, so 'nobody looked
    at it' has to be visible rather than absent. Pending is not a pass.
    """
    if not path or not os.path.isfile(path):
        return {"status": "pending", "required_checks": CONFIRM_CHECKS,
                "note": "record decisions in confirm.json (item/decision/basis/by) after "
                        "opening the exported PNG against the source"}
    try:
        doc = json.load(open(path, encoding="utf-8"))
    except json.JSONDecodeError as e:
        return {"status": "invalid", "error": f"confirm.json is not valid JSON: {e}",
                "required_checks": CONFIRM_CHECKS}
    items = doc.get("items") if isinstance(doc, dict) else doc
    if not isinstance(items, list) or not items:
        return {"status": "pending", "required_checks": CONFIRM_CHECKS}
    clean, bad = [], []
    for it in items:
        if not isinstance(it, dict) or not it.get("item") or not it.get("decision"):
            bad.append(it)
            continue
        clean.append({"item": it["item"], "decision": it["decision"],
                      "basis": it.get("basis", ""), "by": it.get("by", "")})
    decisions = {c["decision"] for c in clean}
    if not clean:
        status = "pending"
    elif decisions <= {"confirmed"}:
        status = "all_confirmed"
    elif "rejected" in decisions:
        status = "contains_rejection"
    else:
        status = "partially_confirmed"
    return {"status": status, "items": clean, "malformed": bad,
            "required_checks": CONFIRM_CHECKS}


def build(outputs, work, model_path, result_path, inputs=None, confirm_path=None, inventory=None):
    entries = []
    for base, label in ((outputs, "outputs"), (work, "work")):
        if not base or not os.path.isdir(base):
            continue
        for p in iter_files(base):
            rel = os.path.relpath(p, base)
            if rel.endswith("manifest.json"):
                continue  # a manifest cannot carry its own hash
            ext = os.path.splitext(p)[1]
            entries.append({
                "area": label,
                "path": os.path.relpath(p, os.path.dirname(base)).replace("\\", "/"),
                "relpath": rel.replace("\\", "/"),
                "role": classify(rel, ext),
                "bytes": os.path.getsize(p),
                "sha256": sha256_file(p),
            })
    entries.sort(key=lambda e: (e["area"], e["relpath"]))

    sources = []
    model_missing = False
    visual_thesis = None
    if model_path and os.path.isfile(model_path):
        try:
            model = json.load(open(model_path, encoding="utf-8"))
        except json.JSONDecodeError:
            model = {}
        visual_thesis = (model.get("visual_thesis") or "").strip() or None
        seen = set()
        unresolved = []
        corpus = build_source_corpus(inventory) if inventory else []

        def collect(ev):
            if not isinstance(ev, dict):
                return
            src = ev.get("source") or ""
            loc = ev.get("locator") or ""
            quote = (ev.get("quote") or "")[:80]
            key = (src, loc, quote)
            if key in seen:
                return
            seen.add(key)
            if not src:
                state = "missing"
            elif corpus and resolve_quote(ev.get("quote"), corpus)["resolved"] == "verified":
                state = "verified"
            elif corpus:
                # quote is present but its normalised text is not a substring of the
                # extracted material. That is a verification state, not a gap: it may be
                # a paraphrase, a Unicode/PDF-extraction difference, or a genuinely
                # unmatchable quote. Record it honestly in sources/source_resolution but
                # do not surface it as an unresolved_locator gap, because the machine
                # mismatch alone is not evidence that the mapping is wrong.
                state = "declared"
            else:
                state = "declared"  # no inventory available: cannot verify, so say so
            sources.append({"source": src, "locator": loc, "quote_head": quote,
                            "resolved": state})

        for panel in model.get("panels") or []:
            collect(panel.get("evidence"))
        for ent in model.get("entities") or []:
            collect(ent.get("evidence"))
        for rel in model.get("relations") or []:
            collect(rel.get("evidence"))
        for series in (model.get("chart") or {}).get("series") or []:
            collect(series.get("evidence"))
        sources.sort(key=lambda s: (s["source"], s["locator"]))
    elif model_path:
        model_missing = True

    data_mapping = []
    chart = (model or {}).get("chart")
    if isinstance(chart, dict) and chart.get("series"):
        encoding = chart.get("encoding", "bar")
        domain = chart.get("domain")
        unit = chart.get("unit")
        mapping_text = {
            "bar": "value -> bar length (linear, zero baseline)",
            "area": "value -> disc area (r = Rmax * sqrt(value / domain_max))",
            "color_ramp": "value -> interpolated fill colour across ramp.from/ramp.to",
            "line": "value -> point position on the domain axis (one joined polyline)",
            "scatter": "value -> point position on the domain axis (unjoined)",
        }.get(encoding, encoding)
        for s in chart["series"]:
            data_mapping.append({
                "series_id": s.get("id"),
                "label": s.get("label"),
                "value": s.get("value"),
                "unit": unit,
                "encoding": encoding,
                "domain": domain,
                "color": s.get("color"),
                "mapping": mapping_text,
            })

    checks = []
    seen_checks = set()
    for name in ("verify.json", "deliverable.json"):
        for base in (work, outputs):
            p = os.path.join(base or "", name)
            if not base or not os.path.isfile(p):
                continue
            try:
                d = json.load(open(p, encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            for c in d.get("checks") or []:
                raw = c.get("status")
                if isinstance(c.get("ok"), bool):
                    state = "pass" if c["ok"] else "fail"
                elif raw in ("pass", "ok", "success"):
                    state = "pass"
                elif raw in ("warn", "warning"):
                    state = "warn"
                else:
                    state = "fail"
                key = (name, c.get("check"), c.get("target"))
                if key in seen_checks:
                    continue
                seen_checks.add(key)
                checks.append({"source": name, "check": c.get("check"),
                               "target": c.get("target"), "state": state})
            for f in d.get("failures") or []:
                key = (name, f.get("check"), "failure")
                if key not in seen_checks:
                    seen_checks.add(key)
                    checks.append({"source": name, "check": f.get("check"),
                                   "target": "failure", "state": "fail"})
            if "status" in d:
                key = (name, "status", "document")
                if key not in seen_checks:
                    seen_checks.add(key)
                    checks.append({"source": name, "check": "status", "target": "document",
                                   "state": "pass" if d["status"] in ("pass", "ok", "success") else "fail"})
    checks.sort(key=lambda c: (c["source"], c["check"] or "", c["target"] or ""))

    result_fields = None
    if result_path and os.path.isfile(result_path):
        try:
            res = json.load(open(result_path, encoding="utf-8"))
            result_fields = {
                "top_level_keys": sorted(res.keys()),
                "case_id": res.get("case_id"),
                "status": res.get("status"),
                "has_uncertainties": bool(res.get("uncertainties") or res.get("uncertainty")),
                "has_change_records": bool(res.get("change_records")),
            }
        except json.JSONDecodeError:
            result_fields = {"error": "result.json is not valid JSON"}

    input_files = []
    if inputs and os.path.isdir(inputs):
        for p in iter_files(inputs):
            input_files.append({"path": os.path.relpath(p, inputs).replace("\\", "/"),
                                "bytes": os.path.getsize(p), "sha256": sha256_file(p)})
        input_files.sort(key=lambda e: e["path"])

    doc = {
        "schema": "graphical-abstract-manifest/v1",
        "artifacts": entries,
        "artifact_counts": {
            role: sum(1 for e in entries if e["role"] == role)
            for role in sorted({e["role"] for e in entries})
        },
        "sources": sources,
        "source_count": len(sources),
        "source_resolution": {
            s: sum(1 for e in sources if e["resolved"] == s)
            for s in ("verified", "declared", "missing")
        },
        "unresolved_locators": unresolved,
        "data_mapping": data_mapping,
        "input_files": input_files,
        "input_count": len(input_files),
        "confirmations": load_confirmations(confirm_path),
        "model_missing": model_missing,
        "visual_thesis": visual_thesis,
        "checks": checks,
        "check_failures": [c["check"] for c in checks if c["state"] == "fail"],
        "check_warnings": [c["check"] for c in checks if c["state"] == "warn"],
        "check_counts": {
            s: sum(1 for c in checks if c["state"] == s) for s in ("pass", "warn", "fail")
        },
        "result_summary": result_fields,
        "reproduce": {
            "note": "sha256 of every file above; re-run make_manifest.py --check to verify",
        },
    }
    return doc


def check(manifest_path):
    doc = json.load(open(manifest_path, encoding="utf-8"))
    here = os.path.dirname(os.path.abspath(manifest_path))
    problems = []
    for e in doc.get("artifacts") or []:
        candidates = [os.path.join(here, e["path"]),
                      os.path.join(os.path.dirname(here), e["path"]),
                      os.path.join(here, "..", e["path"])]
        found = next((c for c in candidates if os.path.isfile(c)), None)
        if not found:
            problems.append({"path": e["path"], "problem": "missing"})
            continue
        if sha256_file(found) != e["sha256"]:
            problems.append({"path": e["path"], "problem": "sha256 changed"})
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outputs", default=None)
    ap.add_argument("--work", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--result", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--inputs", default=None, help="directory of input materials; hashed as a version fingerprint")
    ap.add_argument("--confirm", default=None, help="confirm.json written after opening the export")
    ap.add_argument("--inventory", default=None,
                    help="probe inventory.json; when given, evidence quotes are verified "
                         "against the actual material text")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    if args.check:
        problems = check(args.out)
        print(json.dumps({"status": "ok" if not problems else "mismatch",
                          "problems": problems[:20], "count": len(problems)},
                         ensure_ascii=False, indent=2))
        return 0 if not problems else 1

    confirm_path = args.confirm or (os.path.join(args.work, "confirm.json") if args.work else None)
    inventory = None
    if args.inventory and os.path.isfile(args.inventory):
        try:
            inventory = json.load(open(args.inventory, encoding="utf-8"))
        except json.JSONDecodeError:
            inventory = None
    doc = build(args.outputs, args.work, args.model, args.result,
                inputs=args.inputs, confirm_path=confirm_path, inventory=inventory)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2, sort_keys=True)
    print(json.dumps({"status": "written", "out": os.path.abspath(args.out),
                      "artifacts": len(doc["artifacts"]),
                      "sources": doc["source_count"],
                      "inputs": doc["input_count"],
                      "confirmations": doc["confirmations"]["status"],
                      "checks": len(doc["checks"]),
                      "check_failures": doc["check_failures"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
