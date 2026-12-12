#!/usr/bin/env python3
"""Single entry point for the graphical-abstract skill.

One command name per stage, flags passed through unchanged:

    python abstract.py probe  --input /input --out work/inventory.json
    python abstract.py init   --case /input/case.json --work /app/work --output /app/output
    python abstract.py build  --model work/model.json --outdir /app/output \
                              --work /app/work --inputs /input \
                              --case /input/case.json --result /app/output/result.json
    python abstract.py verify work/model.json work/abstract.svg --out work/verify.json
    python abstract.py export abstract.svg -o /app/output --pdf
    python abstract.py check  --case /input/case.json --result /app/output/result.json
    python abstract.py edit   figure.svg edits.json -o figure_edited.svg

Every stage keeps its own argument parser, so the flags documented in SKILL.md still apply;
this file only makes the skill runnable as one command, which is easier to call correctly
from a harness than a directory of scripts with remembered names.
"""
from __future__ import annotations

import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "scripts")

STAGES = {
    "probe": "parse_sources.py",     # read the material, write an inventory
    "init": "init_result.py",        # scaffold result.json from the case contract
    "build": "build.py",             # render -> read back -> export -> audit -> manifest
    "verify": "verify_abstract.py",  # read back a single SVG
    "export": "export_svg.py",       # PNG / PDF from the SVG
    "check": "check_result.py",      # contract structure check
    "edit": "edit_svg.py",           # in-place edits, with a change log
}

USAGE = """usage: abstract.py <stage> [flags]

stages:
  probe   read case material into work/inventory.json        (--input, --out)
  init    scaffold the output record                          (--case, --work, --output)
  build   the full pipeline                                   (--model, --outdir, --work)
  verify  read back one SVG                                   (MODEL, SVG, --out)
  export  PNG and PDF from an SVG                             (SVG, -o DIR, --pdf)
  check   validate the record against the case contract       (--case, --result)
  edit    apply in-place edits with a log                     (svg, edits, -o OUT)

Run `abstract.py <stage> --help` for the flags of that stage.
"""


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0 if argv else 2
    stage, rest = argv[0], argv[1:]
    if stage not in STAGES:
        print(f"unknown stage {stage!r}\n\n{USAGE}", file=sys.stderr)
        return 2
    target = os.path.join(SCRIPTS, STAGES[stage])
    if not os.path.isfile(target):
        print(f"missing stage implementation: {target}", file=sys.stderr)
        return 2
    # stages import their siblings by bare name; running through runpy does not put the
    # script directory on sys.path the way `python script.py` does
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    sys.argv = [target] + rest
    try:
        runpy.run_path(target, run_name="__main__")
    except SystemExit as exc:            # each stage signals with its own exit code
        return int(exc.code or 0)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
