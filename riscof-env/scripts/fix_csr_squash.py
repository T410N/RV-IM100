#!/usr/bin/env python3
"""D2: a CSR instruction being flushed out of ID must not start a CSR access.

Root cause (origin: the base core, I_5SP).  The CSR read is requested from the
instruction in ID:

    csr_read_address = ((opcode == ENVIRONMENT) && (funct3 != CSR_NONE)) ? raw_imm : 12'hFFF;

even when that instruction is squashed in the same cycle by a redirect from EX
(a jump or a mispredicted branch).  The CSR file drops csr_ready, Control_Unit
raises pc_stall, and PC_Controller holds the PC and discards the redirect: the
paper's D2, where the `ret` of the timing harness falls into the next
function, whose first instruction is a CSR read.  The paper's wording ("a
return that closely follows a CSR read") is backwards: the trigger is the CSR
instruction *behind* the redirect.

Fix, placed by the lineage rule (origin, then inherited):

  every core that decodes the CSR address from ID (5SP ... 7SP_BRAM_Opt,
  8SP_withoutOpt, both widths):
      ... && (funct3 != CSR_NONE) && !<flush out of ID>
  the cores where the "CSR valid. (ID->IO)" optimization replaced the decode
  as the access trigger (7SP_BRAM_Opt, 8SP):
      .valid_csr_address(trapped ? 1'b1 : (ID_valid_csr_address && !<flush out of ID>))

  <flush out of ID> is the flush of the register after ID: ID_EX_flush, or
  ID_EXR_flush on the 8-stage cores.  On 8SP the directed sweep passes without
  the gate, but no structural argument shows it is physically unnecessary
  there, so it is inherited.

Directed test: directed/csr_ret.py (1200 cases).  R1: 5SP/6SP 1076, 7SP to
7SP_BRAM_Opt 1176, 8SP_withoutOpt 1180, 8SP 1200; with the fix, 1200 on all 16.
The inherited fix also removes the patterns first seen as F2 (7SP, 7SP_BRAM)
and F3 (7SP_BRAM_Opt, 8SP_withoutOpt): one defect, one origin.

Usage:
    scripts/fix_csr_squash.py --dry-run [--list FILE]
    scripts/fix_csr_squash.py
"""
import argparse
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "RV-IM100_RTL", "project_files"))
ROOTS = ["codes/RV32s", "codes/RV64s", "RV32s/SoCs", "RV32s/cores", "RV64s/SoCs", "RV64s/cores"]
EXCLUDE = ("/archive/", ".runs", ".cache", ".gen", "ackup")
DECODE = "csr_read_address = ((opcode == `OPCODE_ENVIRONMENT) && (funct3 != `CSR_NONE))"
VALID = ".valid_csr_address(trapped ? 1'b1 : ID_valid_csr_address),"


def flush_for(project):
    return "ID_EXR_flush" if "8SP" in project else "ID_EX_flush"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list")
    args = ap.parse_args()
    done, errors, paths = 0, [], []
    for root in ROOTS:
        for dp, _ds, fs in os.walk(os.path.join(REPO, root)):
            if any(x in dp for x in EXCLUDE):
                continue
            for f in fs:
                if not f.endswith(".v") or f.endswith("_SoC_TOP.v"):
                    continue
                p = os.path.join(dp, f)
                src = open(p, newline="", errors="replace").read()
                if DECODE not in src and VALID not in src:
                    continue
                rel = os.path.relpath(p, REPO)
                fl = flush_for(rel.split(os.sep)[2])
                if not re.search(r"\b%s\b" % fl, src):
                    errors.append("%s: no %s" % (rel, fl))
                    continue
                out, what = src, []
                if out.count(DECODE) > 1 or out.count(VALID) > 1:
                    errors.append("%s: pattern found more than once" % rel)
                    continue
                if DECODE in out:
                    out = out.replace(DECODE, DECODE[:-1] + " && !%s)" % fl)
                    what.append("decode gate")
                if VALID in out:
                    out = out.replace(VALID, ".valid_csr_address(trapped ? 1'b1 : "
                                             "(ID_valid_csr_address && !%s))," % fl)
                    what.append("valid gate")
                done += 1
                paths.append(rel)
                print("%-110s %s (%s)" % (rel, " + ".join(what), fl))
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
