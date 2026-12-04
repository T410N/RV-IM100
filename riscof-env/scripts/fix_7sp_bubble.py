#!/usr/bin/env python3
"""IM_7SP: hold the second redirect bubble while the IF/IO register is stalled.

Defect (RV32IM_7SP and RV64IM_7SP, the LUT-memory ablation variant): after a
predicted-taken redirect, IF_IO_Register inserts a second bubble from
flush_reg without checking IF_IO_stall, and schedules the load-use bubble the
same way.  When a stall (an M-op starting, a load-use hazard) overlaps the
redirect window, the bubble is spent while IO is frozen and the instruction
stream goes out of step:

  * an M-op directly before a predicted-taken branch: the branch target
    commits twice (directed/mext_branch.py, 104/1248 RV64 and 64/768 RV32 cases);
  * a taken back-edge in CoreMark admits one wrong-path instruction per
    iteration (R1 T6; 73 inserted instructions over 24M in lock-step vs 5SP).

7SP_BRAM and every later variant already carry the guarded form (R1 fix
"flush_reg && !IF_IO_stall", rtl-patches/7SP_BRAM_if_io_bubble_fix.patch).
This applies the same two guards to the 7SP copies:

    else if (flush_reg) begin            -> else if (flush_reg && !IF_IO_stall) begin
    if (load_use_hazard && flush_reg)    -> if (load_use_hazard && flush_reg && !IF_IO_stall)

Usage:
    scripts/fix_7sp_bubble.py --dry-run [--list FILE]
    scripts/fix_7sp_bubble.py
"""
import argparse
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "RV-IM100_RTL", "project_files"))
ROOTS = ["codes/RV32s", "codes/RV64s", "RV32s/SoCs", "RV32s/cores", "RV64s/SoCs", "RV64s/cores"]
EXCLUDE = ("/archive/", ".runs", ".cache", ".gen", "ackup")
EDITS = [("        else if (flush_reg) begin\n", "        else if (flush_reg && !IF_IO_stall) begin\n"),
         ("        if (load_use_hazard && flush_reg) begin",
          "        if (load_use_hazard && flush_reg && !IF_IO_stall) begin")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list")
    args = ap.parse_args()
    done, errors, paths = 0, [], []
    for root in ROOTS:
        for dp, _ds, fs in os.walk(os.path.join(REPO, root)):
            if any(x in dp for x in EXCLUDE) or "IF_IO_Register.v" not in fs:
                continue
            p = os.path.join(dp, "IF_IO_Register.v")
            src = open(p, newline="").read()
            if EDITS[0][0] not in src:
                continue
            rel = os.path.relpath(p, REPO)
            if "7SP" not in rel.split(os.sep)[2] or "BRAM" in rel.split(os.sep)[2]:
                errors.append("%s: unguarded flush_reg outside IM_7SP" % rel)
                continue
            out = src
            for old, new in EDITS:
                if out.count(old) != 1:
                    errors.append("%s: %r found %d times" % (rel, old.strip(), out.count(old)))
                    break
                out = out.replace(old, new)
            else:
                done += 1
                paths.append(rel)
                print(rel)
                if not args.dry_run:
                    open(p, "w", newline="").write(out)
    if args.list:
        open(args.list, "w").write("\n".join(sorted(paths)) + "\n")
    print("\n%s %d files, %d errors" % ("would patch" if args.dry_run else "patched", done, len(errors)))
    for e in errors:
        print("!! " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
