#!/usr/bin/env python3
"""Directed test: identification and counter CSRs are consistent along the lineage (N9, N10).

Reads misa, mvendorid, marchid, mimpid, mhartid and, on RV32, mcycleh and
minstreth, on every simulator given, and checks:

  * misa has MXL for the width and exactly the I (and M) extension bits of
    the variant's ISA -- R1's RV64IM_7SP_BRAM_Opt reported bit 7 instead (N10);
  * on RV32, mcycleh/minstreth are readable and consistent with a 64-bit
    counter: the high half must not be the low half and must be 0 in a short
    run (R1's RV32IM_8SP has no upper halves; N9);
  * the identification constants of each variant are printed, so the lineage
    can be compared at a glance (variants of one width should agree from the
    point where a constant was last changed).

Usage:
    directed/csr_ids.py --xlen 32|64 SIM [SIM ...]
"""
import argparse
import os
import subprocess
import sys
import tempfile

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREFIX = "riscv64-unknown-elf-"
SIG = 0x10000100
CSRS32 = ["misa", "mvendorid", "marchid", "mimpid", "mhartid", "mcycle", "mcycleh", "minstret", "minstreth"]
CSRS64 = ["misa", "mvendorid", "marchid", "mimpid", "mhartid", "mcycle", "minstret"]


def gen(xlen):
    sreg = "sd" if xlen == 64 else "sw"
    xb = xlen // 8
    n5 = "nop; nop; nop; nop; nop"
    a = [".section .text.init", ".globl _start", "_start:", "    li s0, 0x%x" % SIG, "    " + n5]
    for i, c in enumerate(CSRS64 if xlen == 64 else CSRS32):
        a += ["    csrr t0, %s" % c, "    " + n5, "    %s t0, %d(s0)" % (sreg, i * xb)]
    a += ["    " + n5, "    li t0, 0x10010000", "    li t1, 1", "    sw t1, 0(t0)", "1:  j 1b"]
    return "\n".join(a) + "\n"


def sim_path(s):
    if os.path.isfile(s):
        return os.path.abspath(s)
    if s.startswith("r1:"):
        return os.path.join(ENV, "build_r1_frozen", s[3:], "Vsim_top")
    return os.path.join(ENV, "build", s, "Vsim_top")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlen", type=int, choices=(32, 64), required=True)
    ap.add_argument("sims", nargs="+")
    args = ap.parse_args()
    x = args.xlen
    names = CSRS64 if x == 64 else CSRS32
    work = tempfile.mkdtemp(prefix="csr_ids_")
    src, elf, binf, hexf = (os.path.join(work, "ids.%s" % e) for e in ("S", "elf", "bin", "hex"))
    open(src, "w").write(gen(x))
    march, mabi = ("rv64i_zicsr", "lp64") if x == 64 else ("rv32i_zicsr", "ilp32")
    subprocess.check_call([PREFIX + "gcc", "-march=" + march, "-mabi=" + mabi, "-nostdlib", "-nostartfiles",
                           "-T", os.path.join(ENV, "plugins/rv_im100/env/link.ld"), src, "-o", elf])
    subprocess.check_call([PREFIX + "objcopy", "-O", "binary", "-j", ".text.init", elf, binf])
    blob = open(binf, "rb").read()
    blob += b"\0" * (-len(blob) % 4)
    open(hexf, "w").write("".join("%08x\n" % int.from_bytes(blob[i:i + 4], "little")
                                  for i in range(0, len(blob), 4)))
    xb = x // 8
    fails = 0
    print("%-28s %-18s %-18s %-18s %-10s %-10s %s" % ("sim", "misa", "mvendorid", "marchid", "mimpid",
                                                      "mhartid", "checks"))
    for s in args.sims:
        sig = os.path.join(work, "sig.txt")
        if os.path.exists(sig):
            os.remove(sig)
        subprocess.run([sim_path(s), "+HEX=" + hexf, "+SIG_BEGIN=%x" % SIG,
                        "+SIG_END=%x" % (SIG + len(names) * xb), "+SIG_FILE=" + sig, "+MAX_CYCLES=100000"],
                       capture_output=True, text=True)
        w = [int(l, 16) for l in open(sig)] if os.path.exists(sig) else []
        if xb == 8:
            w = [w[k] | (w[k + 1] << 32) for k in range(0, len(w), 2)]
        v = dict(zip(names, w))
        ext_m = "IM" in os.path.basename(s) or "IM" in s
        exp_misa = ((2 if x == 64 else 1) << (x - 2)) | (1 << 8) | ((1 << 12) if ext_m else 0)
        bad = []
        if v.get("misa") != exp_misa:
            bad.append("misa expected 0x%x" % exp_misa)
        if x == 32:
            if v.get("mcycleh") != 0 or v.get("minstreth") != 0:
                bad.append("mcycleh/minstreth not 0 in a short run")
        fails += bool(bad)
        f = lambda k: "0x%x" % v[k] if k in v else "-"  # noqa: E731
        print("%-28s %-18s %-18s %-18s %-10s %-10s %s" % (s, f("misa"), f("mvendorid"), f("marchid"),
                                                          f("mimpid"), f("mhartid"),
                                                          "ok" if not bad else "; ".join(bad)))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
