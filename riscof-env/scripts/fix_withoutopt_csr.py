#!/usr/bin/env python3
"""RV32IM_8SP_withoutOpt: inherit 8SP's CSR file, minus the RTL optimization.

8SP_withoutOpt is 8SP with the RTL timing optimizations removed.  After N9,
8SP carries RV32IM_7SP_BRAM_Opt's CSR_File.v: 64-bit counters with
mcycleh/minstreth and the RV64-style identification constants ("RISC-KC!",
"RV32IM", "NANA").  withoutOpt still had the RV32I base's constants ("RVKC",
"46S5", "46I1", "RKC0") and a 32-bit-declared counter reset value.

The one difference 8SP_withoutOpt legitimately keeps is the optimization
itself: "CSR valid. (ID->IO)" (Table I) moves the CSR address validation into
the IO stage and hands it to the CSR file as the `valid_csr_address` input;
withoutOpt validates internally.  So the new withoutOpt file is 8SP's file
with exactly that swapped back:

  - the `input valid_csr_address,` port is removed;
  - withoutOpt's own `wire valid_csr_address; assign valid_csr_address = ...;`
    (taken verbatim from its current file) is inserted after `wire csr_access;`.

Everything else is 8SP's.  The script checks that the result differs from
8SP's file only in those lines.

Usage:
    scripts/fix_withoutopt_csr.py --dry-run [--list FILE]
    scripts/fix_withoutopt_csr.py
"""
import argparse
import difflib
import hashlib
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "RV-IM100_RTL", "project_files"))
ROOTS = ["RV32s/SoCs", "RV32s/cores", "codes/RV32s"]
EXCLUDE = ("/archive/", ".runs", ".cache", ".gen", "ackup")
SRC_8SP = "codes/RV32s/RV32IM_8SP/CSR_File.v"
SRC_8SP_MD5 = "da1a08b91fb71479b198c19c6f29b790"     # 7SP_BRAM_Opt's file, inherited by N9
OLD_MD5 = "b87c8a70b6ff499254ae461a645fe091"


def build(old):
    m = re.search(r"\n([ \t]*wire valid_csr_address;\n)", old)
    a = re.search(r"\n([ \t]*assign valid_csr_address = .*?;[^\n]*\n)", old, re.S)
    if not m or not a:
        raise ValueError("withoutOpt's internal validation not found")
    s8 = open(os.path.join(REPO, SRC_8SP)).read()
    if s8.count("    input valid_csr_address,\n") != 1 or s8.count("    wire csr_access;\n") != 1:
        raise ValueError("8SP file not as expected")
    new = s8.replace("    input valid_csr_address,\n", "")
    new = new.replace("    wire csr_access;\n",
                      "    wire csr_access;\n" + m.group(1) + a.group(1), 1)
    changed = [l for l in difflib.unified_diff(s8.splitlines(), new.splitlines(), lineterm="", n=0)
               if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    removed = [l for l in changed if l.startswith("-")]
    if removed != ["-    input valid_csr_address,"]:
        raise ValueError("unexpected removed lines: %r" % removed)
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list")
    args = ap.parse_args()
    if hashlib.md5(open(os.path.join(REPO, SRC_8SP), "rb").read()).hexdigest() != SRC_8SP_MD5:
        sys.exit("!! RV32IM_8SP's CSR file is not the N9 version; apply fix_csr_lineage.py first")
    done, errors, paths, new = 0, [], [], None
    for root in ROOTS:
        for dp, _ds, fs in os.walk(os.path.join(REPO, root)):
            if any(x in dp for x in EXCLUDE) or "CSR_File.v" not in fs:
                continue
            p = os.path.join(dp, "CSR_File.v")
            rel = os.path.relpath(p, REPO)
            if not rel.split(os.sep)[2].startswith("RV32IM_8SP_withoutOpt"):
                continue
            data = open(p, "rb").read()
            md5 = hashlib.md5(data).hexdigest()
            text = data.decode()
            if "input valid_csr_address" not in text and "RISC-KC" in text:
                continue                                  # already patched
            if md5 != OLD_MD5:
                errors.append("%s: unexpected file %s" % (rel, md5[:8]))
                continue
            try:
                out = build(data.decode())
            except ValueError as e:
                errors.append("%s: %s" % (rel, e))
                continue
            if new is None:
                new = out
            done += 1
            paths.append(rel)
            print(rel)
            if not args.dry_run:
                open(p, "w").write(out)
    if args.list:
        open(args.list, "w").write("\n".join(sorted(paths)) + "\n")
    print("\n%s %d files, %d errors" % ("would patch" if args.dry_run else "patched", done, len(errors)))
    for e in errors:
        print("!! " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
