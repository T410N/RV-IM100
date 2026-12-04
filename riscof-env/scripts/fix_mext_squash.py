#!/usr/bin/env python3
"""Squash the fetch behind a predicted-taken branch even when an M-op is in ID.

Defect (all 7/8-stage variants, both widths; the AAPG non-termination of
Table III): IF_IO_Register gates the predicted-taken squash with !is_m_extend,

    if (flush || (branch_estimation && !IF_IO_stall && !is_m_extend) || ...)
    wire est_squash = branch_estimation && !IF_IO_stall && !is_m_extend;

so while an M-extension instruction occupies ID, neither bubble is inserted and,
when the prediction is correct, the sequential instruction behind the branch
commits.  The fix removes the !is_m_extend term from both expressions; the
squash then behaves exactly as for any other instruction in ID.  The now-unused
is_m_extend wire is left in place so the diff stays minimal (synthesis drops it).

Reproduced and checked by directed/mext_branch.py (every M opcode x padding
0-7 x gap 0-3 x three branch kinds against the 5-stage reference) and by
directed/aapg_vs_ref.py.

Usage:
    scripts/fix_mext_squash.py --dry-run
    scripts/fix_mext_squash.py
"""
import argparse
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "RV-IM100_RTL", "project_files"))
ROOTS = ["codes/RV32s", "codes/RV64s", "RV32s/SoCs", "RV32s/cores", "RV64s/SoCs", "RV64s/cores"]
EXCLUDE = ("/archive/", ".runs", ".cache", ".gen", "ackup")
EDITS = [
    ("if (flush || (branch_estimation && !IF_IO_stall && !is_m_extend) || (jump && !IF_IO_stall)) begin",
     "if (flush || (branch_estimation && !IF_IO_stall) || (jump && !IF_IO_stall)) begin"),
    ("wire est_squash = branch_estimation && !IF_IO_stall && !is_m_extend;",
     "wire est_squash = branch_estimation && !IF_IO_stall;"),
]


def files():
    for root in ROOTS:
        for dp, _ds, fs in os.walk(os.path.join(REPO, root)):
            if any(x in dp for x in EXCLUDE):
                continue
            if "IF_IO_Register.v" in fs:
                yield os.path.join(dp, "IF_IO_Register.v")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list", help="write the paths of the files to patch here")
    args = ap.parse_args()
    done = skipped = 0
    errors, paths = [], []
    for p in sorted(files()):
        src = open(p, newline="").read()
        if "!is_m_extend" not in src:
            skipped += 1
            continue
        out, n = src, []
        for old, new in EDITS:
            n.append(out.count(old))
            out = out.replace(old, new)
        if n[0] != 1 or n[1] not in (0, 1) or "!is_m_extend" in out:
            errors.append("%s: unexpected form (squash arm %d, est_squash %d)"
                          % (os.path.relpath(p, REPO), n[0], n[1]))
            continue
        done += 1
        paths.append(os.path.relpath(p, REPO))
        print("%-110s squash arm, %s" % (paths[-1], "est_squash" if n[1] else "no est_squash"))
        if not args.dry_run:
            open(p, "w", newline="").write(out)
    if args.list:
        open(args.list, "w").write("\n".join(paths) + "\n")
    print("\n%s %d files, %d already patched, %d errors"
          % ("would patch" if args.dry_run else "patched", done, skipped, len(errors)))
    for e in errors:
        print("!! " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
