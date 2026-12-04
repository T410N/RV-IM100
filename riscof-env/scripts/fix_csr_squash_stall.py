#!/usr/bin/env python3
"""D2, timing-neutral form: a stalled pipeline keeps the instruction that redirects.

Supersedes the decode gate of fix_csr_squash.py, which put branch resolution,
the CSR address, csr_ready and pc_stall in series and cost the 5-stage cores
about 11% core-only Fmax (logs/r2_freeze/coresynth_attribution.txt).

Mechanism of D2 (origin: the base core, I_5SP).  A redirect (a jump, or a
mispredicted branch) resolves while a younger CSR instruction is in ID.  Its
CSR access drops csr_ready, which stalls every stage and raises pc_stall, so
the PC discards the redirect.  In the same cycle the Hazard_Unit still raises
the redirect flushes.  A flushed register loads a NOP even while stalled, and
the register in front of the redirecting stage (ID_EX on 5SP) is among them:
the redirecting instruction itself is overwritten, its redirect is never
repeated, and execution falls through.

Fix: the flush of the register in front of the redirecting stage waits for
csr_ready.  While csr_ready is low the redirecting instruction stays where it
is (every stage stalls on !csr_ready in every variant, and every pc_stall
includes !csr_ready); the CSR handshake returns csr_ready the next cycle, the
instruction redirects again and the flushes proceed.  The cost is the one stall
cycle every CSR access already takes.  Flushes of younger stages are left as
they are: what they remove is on the wrong path anyway.

This is the guard the R1 RTL already has on the EX_EX2 flush of a mispredicted
branch in 7SP_BRAM, 7SP_BRAM_Opt, 8SP and 8SP_withoutOpt
(`if (write_done && csr_ready && ...) EX_EX2_flush`), which is why 8SP never
showed D2.  The fix completes it for the redirect sources that lack it.
Guarding the whole redirect block instead (the first form tried) also works
but puts csr_ready on the IF_IO flush pins; on 8SP_withoutOpt, whose CSR file
validates the address combinationally, that cost 10% (RV32) and 6% (RV64)
core-only Fmax (logs/r2_timing/coresynth, d2c).

Sites, by lineage node (the redirecting stage, and the register in front of it):
  5SP             miss, jump in EX      ID_EX_flush
  6SP             jump in EX            ID_EX_flush
                  miss in EX2           EX_EX2_flush
  7SP             jump in EX            ID_EX_flush (jump branch)
                  miss in EX2           EX_EX2_flush (miss branch)
  7SP_BRAM        jump in EX            ID_EX_flush (jump branch); miss already guarded
  7SP_BRAM_Opt    jump in EX2           EX_EX2_flush (jump branch); miss already guarded
  8SP             jump in EX2           EX_EX2_flush (jump branch); miss already guarded
  8SP_withoutOpt  jump in EX            EXR_EX_flush (jump branch); miss already guarded
On 6SP the ID_EX guard also covers the miss case, where ID_EX holds a younger
instruction; holding it one more cycle is harmless.

The gates added by fix_csr_squash.py are removed in the same projects:
    decode  ... && (funct3 != `CSR_NONE) && !ID_EX_flush)   -> ... (funct3 != `CSR_NONE))
    valid   (ID_valid_csr_address && !ID_EX_flush)          -> ID_valid_csr_address
(ID_EXR_flush on the 8-stage cores).  Input: the D2-gated tree
(rtl-patches/pre_csr_squash_stall_backup.tar.gz holds those files).

Usage:
    scripts/fix_csr_squash_stall.py --dry-run [--list FILE]
    scripts/fix_csr_squash_stall.py [--repo TREE]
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
GATED_DECODE = re.compile(re.escape(DECODE[:-1]) + r" && !(ID_EXR?_flush)\)")
GATED_VALID = re.compile(r"\.valid_csr_address\(trapped \? 1'b1 : \(ID_valid_csr_address && !(ID_EXR?_flush)\)\),")

W = r"[ \t]*"
NL = W + r"(?://[^\n]*)?\n" + W          # end of line (optional comment) and indentation
SITES = {
    "5sp": r"(if \(trap_done && \(branch_prediction_miss \|\| EX_jump\)\) begin" + NL +
           r"IF_ID_flush" + W + "=" + W + r"1'b1;" + NL + r"ID_EX_flush" + W + "=" + W + r")1'b1;",
    "6sp_idex": r"(if \(trap_done && \(branch_prediction_miss \|\| \(EX_jump && !load_use_hazard\)\)\) begin" + NL +
                r"IF_ID_flush" + W + "=" + W + r"1'b1;" + NL + r"ID_EX_flush" + W + "=" + W + r")1'b1;",
    "6sp_miss": r"(ID_EX_flush = csr_ready;" + NL + r"if \(branch_prediction_miss\) begin" + NL +
                r"EX_EX2_flush" + W + "=" + W + r")1'b1;",
    "7sp_miss": r"(if \(branch_prediction_miss\) begin" + NL + r"ID_EX_flush" + W + "=" + W + r"1'b1;" + NL +
                r"EX_EX2_flush" + W + "=" + W + r")1'b1;",
    "jump_ex": r"(else if \(EX_jump && !load_use_hazard && !pth_done_flush(?: && write_done)?\) begin" + NL +
               r"ID_EX_flush" + W + "=" + W + r")1'b1;",
    "jump_ex2": r"(else if \(EX2_jump && !pth_done_flush && write_done\) begin" + NL +
                r"EX_EX2_flush" + W + "=" + W + r")1'b1;",
    "jump_exr": r"(else if \(EX_jump && !pth_done_flush && write_done\) begin" + NL +
                r"ID_EXR_flush" + W + "=" + W + r"1'b1;" + NL + r"EXR_EX_flush" + W + "=" + W + r")1'b1;",
}
SITES = {k: re.compile(v) for k, v in SITES.items()}
ORDER = ["5sp", "6sp_idex", "6sp_miss", "7sp_miss", "jump_ex", "jump_ex2", "jump_exr"]
EXPECT = {"5SP": {"5sp"}, "6SP": {"6sp_idex", "6sp_miss"}, "7SP": {"7sp_miss", "jump_ex"},
          "7SP_BRAM": {"jump_ex"}, "7SP_BRAM_Opt": {"jump_ex2"}, "8SP": {"jump_ex2"},
          "8SP_withoutOpt": {"jump_exr"}}
MISS_GUARD = re.compile(r"if \(write_done && csr_ready && !div_start && !div_busy && !mul_start && !mul_busy\) begin"
                        + NL + r"EX_EX2_flush")
NODE_RE = re.compile(r"(8SP_withoutOpt|8SP|7SP_BRAM_Opt|7SP_BRAM|7SP|6SP|5SP)")
GUARDED = "= csr_ready;"


def node_of(rel):
    project = rel.split(os.sep)[2]
    m = NODE_RE.search(project)
    if not m:
        raise ValueError("cannot tell the lineage node of %s" % project)
    return m.group(1)


def patch_hazard(t, node):
    if GUARDED in t and "_flush = csr_ready;" in t:
        return t, ["already"]
    found = []
    for k in ORDER:
        n = len(SITES[k].findall(t))
        if n > 1:
            raise ValueError("site %s found %d times" % (k, n))
        if n == 1:
            t = SITES[k].sub(lambda m: m.group(1) + "csr_ready;", t)
            found.append(k)
    if set(found) != EXPECT[node]:
        raise ValueError("node %s: sites %s, expected %s" % (node, found, sorted(EXPECT[node])))
    if node in ("7SP_BRAM", "7SP_BRAM_Opt", "8SP", "8SP_withoutOpt") and not MISS_GUARD.search(t):
        raise ValueError("node %s: the R1 miss guard is missing" % node)
    if not re.search(r"input\s+(wire\s+)?csr_ready\b", t):
        raise ValueError("no csr_ready input")
    return t, found


def patch_gates(t):
    what = []
    for rx, plain, name in ((GATED_DECODE, DECODE, "decode gate"), (GATED_VALID, VALID, "valid gate")):
        n = len(rx.findall(t))
        if n > 1:
            raise ValueError("%s found %d times" % (name, n))
        if n == 1:
            t = rx.sub(lambda m: plain, t)
            what.append("%s removed" % name)
    return t, what


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list")
    ap.add_argument("--repo", default=REPO, help="tree to patch (default: the repository copy)")
    args = ap.parse_args()
    errors, paths, n_hz, n_gate = [], [], 0, 0
    for root in ROOTS:
        for dp, _ds, fs in os.walk(os.path.join(args.repo, root)):
            if any(x in dp for x in EXCLUDE):
                continue
            for f in sorted(fs):
                if not f.endswith(".v") or f.endswith("_SoC_TOP.v"):
                    continue
                p = os.path.join(dp, f)
                src = open(p, newline="", errors="replace").read()
                hz = f == "Hazard_Unit.v"
                if not hz and not (GATED_DECODE.search(src) or GATED_VALID.search(src)):
                    continue
                rel = os.path.relpath(p, args.repo)
                try:
                    out, what = patch_hazard(src, node_of(rel)) if hz else patch_gates(src)
                except ValueError as e:
                    errors.append("%s: %s" % (rel, e))
                    continue
                if out == src:
                    continue
                n_hz += hz
                n_gate += not hz
                paths.append(rel)
                print("%-110s %s" % (rel, ", ".join(what)))
                if not args.dry_run:
                    open(p, "w", newline="").write(out)
    if args.list:
        open(args.list, "w").write("\n".join(sorted(paths)) + "\n")
    print("\n%s %d files (%d Hazard_Unit, %d gated tops), %d errors"
          % ("would patch" if args.dry_run else "patched", len(paths), n_hz, n_gate, len(errors)))
    for e in errors:
        print("!! " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
