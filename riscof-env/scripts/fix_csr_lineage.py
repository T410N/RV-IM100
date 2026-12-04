#!/usr/bin/env python3
"""Make CSR_File.v follow the lineage (N9, N10).

N9   RV32IM_8SP carries a CSR file older than both its predecessor
     RV32IM_7SP_BRAM_Opt and its ablation sibling RV32IM_8SP_withoutOpt:
     32-bit mcycle/minstret without the mcycleh/minstreth upper halves (the
     8SP top already validates B80/B82, so reading them returned 0) and the
     identification constants of the original RV32I base.  Under the lineage
     rule 8SP inherits its predecessor's file: every RV32IM_8SP copy is
     replaced by RV32IM_7SP_BRAM_Opt's CSR_File.v (identical port list,
     including the valid_csr_address input that 8SP drives).

N10  RV64IM_7SP_BRAM_Opt reports misa = 0x8000_0000_0000_0080 (bit 7), while
     its predecessor RV64IM_7SP_BRAM and its successor RV64IM_8SP report the
     correct 0x8000_0000_0000_1100 (I and M).  The value is corrected to its
     neighbours'.

Usage:
    scripts/fix_csr_lineage.py --dry-run [--list FILE]
    scripts/fix_csr_lineage.py
"""
import argparse
import hashlib
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "RV-IM100_RTL", "project_files"))
ROOTS = ["codes/RV32s", "codes/RV64s", "RV32s/SoCs", "RV32s/cores", "RV64s/SoCs", "RV64s/cores"]
EXCLUDE = ("/archive/", ".runs", ".cache", ".gen", "ackup")
N9_SOURCE = "codes/RV32s/RV32IM_7SP_BRAM_Opt/CSR_File.v"
N9_SOURCE_MD5 = "da1a08b91fb71479b198c19c6f29b790"
N9_OLD_MD5 = "832b1e82"
N10_OLD = "64'h80000000_00000080;"
N10_NEW = "64'h80000000_00001100;"


def project(rel):
    return rel.split(os.sep)[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list")
    args = ap.parse_args()
    src9 = open(os.path.join(REPO, N9_SOURCE), "rb").read()
    if hashlib.md5(src9).hexdigest() != N9_SOURCE_MD5:
        sys.exit("!! N9 source is not the expected 7SP_BRAM_Opt file")
    done, errors, paths = 0, [], []
    for root in ROOTS:
        for dp, _ds, fs in os.walk(os.path.join(REPO, root)):
            if any(x in dp for x in EXCLUDE) or "CSR_File.v" not in fs:
                continue
            p = os.path.join(dp, "CSR_File.v")
            rel = os.path.relpath(p, REPO)
            proj = project(rel)
            data = open(p, "rb").read()
            md5 = hashlib.md5(data).hexdigest()
            if proj.startswith("RV32IM_8SP") and "withoutOpt" not in proj:
                if md5 == N9_SOURCE_MD5:
                    continue
                if not md5.startswith(N9_OLD_MD5):
                    errors.append("%s: unexpected RV32IM_8SP CSR file %s" % (rel, md5[:8]))
                    continue
                out, what = src9, "N9: replace with RV32IM_7SP_BRAM_Opt's file"
            elif proj.startswith("RV64IM_7SP_BRAM_Opt"):
                text = data.decode()
                if N10_OLD not in text:
                    continue
                if text.count(N10_OLD) != 1:
                    errors.append("%s: misa literal found %d times" % (rel, text.count(N10_OLD)))
                    continue
                out, what = text.replace(N10_OLD, N10_NEW).encode(), "N10: misa 0x...0080 -> 0x...1100"
            else:
                continue
            done += 1
            paths.append(rel)
            print("%-110s %s" % (rel, what))
            if not args.dry_run:
                open(p, "wb").write(out)
    if args.list:
        open(args.list, "w").write("\n".join(sorted(paths)) + "\n")
    print("\n%s %d files, %d errors" % ("would patch" if args.dry_run else "patched", done, len(errors)))
    for e in errors:
        print("!! " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
