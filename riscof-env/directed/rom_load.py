#!/usr/bin/env python3
"""Directed regression test: loads from ROM (instruction memory) under pipeline stalls.

Defect D4 (RV64IM_7SP, paper V-D): `lbu` from ROM returns 0 (12 times per
qrduino run).  Hypothesis under test: on IM_7SP the ROM data port is a
registered read addressed by EX2_alu_result and re-read on every clock edge,
with no stall hold (7SP_BRAM and later gate it with read_stall = EX_MEM_stall).
A ROM load held in MEM by a stall then picks up the read of whatever is in
EX2 on the next edge -- 0 whenever that address is not in ROM.

Sweep: every load width the ISA has, at every naturally aligned offset of a
16-byte ROM table; followed after GAP 0..3 independent ALU instructions by a
staller (none / mul / div / csrr mcycle).  Each loaded value is stored to the
signature; the expected value is computed from the table, and the frozen
5-stage core of the same ISA is run as a second oracle.

Usage:
    directed/rom_load.py --xlen 32|64 SIM [SIM ...]
        SIM: path to a Vsim_top, a build/ dir name, or r1:<dir> for build_r1_frozen/
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREFIX = "riscv64-unknown-elf-"
SIG = 0x10000100
TABLE = [0x13, 0x22, 0x31, 0x40, 0x5f, 0x6e, 0x7d, 0x8c,
         0x9b, 0xaa, 0xb9, 0xc8, 0xd7, 0xe6, 0xf5, 0x04]   # no zero byte except the last
LOADS32 = [("lb", 1, True), ("lbu", 1, False), ("lh", 2, True), ("lhu", 2, False), ("lw", 4, True)]
LOADS64 = LOADS32 + [("lwu", 4, False), ("ld", 8, True)]
STALLERS = ["none", "mul", "div", "csrr"]
STALLERS_I = ["none", "csrr"]      # --isa i: the I variants have no mul/div
ISA = "im"
GAPS = range(4)


def cases(xlen):
    for op, size, signed in (LOADS64 if xlen == 64 else LOADS32):
        for off in range(0, 16, size):
            for st in (STALLERS if ISA == "im" else STALLERS_I):
                for gap in GAPS:
                    yield op, size, signed, off, st, gap


def expected(xlen, size, signed, off):
    raw = int.from_bytes(bytes(TABLE[off:off + size]), "little")
    if signed and raw >> (8 * size - 1):
        raw -= 1 << (8 * size)
    return raw & ((1 << xlen) - 1)


def gen(xlen):
    sreg = "sd" if xlen == 64 else "sw"
    xb = xlen // 8
    n5 = "nop; nop; nop; nop; nop"
    a = [".section .text.init", ".globl _start", "_start:",
         "    li s0, 0x%x" % SIG, "    la s1, rom_table",
         "    li a1, 0x7654321", "    li a2, 0x1d3", "    " + n5]
    staller = {"none": [], "mul": ["    mul t0, a1, a2"], "div": ["    div t0, a1, a2"],
               "csrr": ["    csrr t0, mcycle"]}
    for op, size, signed, off, st, gap in cases(xlen):
        a += ["    li a0, 0", "    " + n5,
              "    %s a0, %d(s1)" % (op, off)]
        a += ["    addi t6, x0, %d" % k for k in range(gap)]
        a += staller[st]
        a += ["    " + n5, "    %s a0, 0(s0)" % sreg, "    addi s0, s0, %d" % xb]
    a += ["    " + n5, "    li t0, 0x10010000", "    li t1, 1", "    sw t1, 0(t0)", "1:  j 1b",
          "    .balign 16", "rom_table:"]
    a += ["    .byte " + ", ".join("0x%02x" % b for b in TABLE)]
    return "\n".join(a) + "\n"


def build(xlen, work):
    src, elf, binf, hexf = (os.path.join(work, "rom_load%d%s.%s" % (xlen, ISA, e))
                            for e in ("S", "elf", "bin", "hex"))
    open(src, "w").write(gen(xlen))
    march, mabi = ("rv64%s_zicsr" % ISA, "lp64") if xlen == 64 else ("rv32%s_zicsr" % ISA, "ilp32")
    subprocess.check_call([PREFIX + "gcc", "-march=" + march, "-mabi=" + mabi, "-nostdlib",
                           "-nostartfiles", "-T",
                           os.path.join(ENV, "plugins/rv_im100/env/link.ld"), src, "-o", elf])
    subprocess.check_call([PREFIX + "objcopy", "-O", "binary", "-j", ".text.init", elf, binf])
    blob = open(binf, "rb").read()
    blob += b"\0" * (-len(blob) % 4)
    with open(hexf, "w") as f:
        for i in range(0, len(blob), 4):
            f.write("%08x\n" % int.from_bytes(blob[i:i + 4], "little"))
    return hexf


def sim_path(s):
    if os.path.isfile(s):
        return os.path.abspath(s)
    if s.startswith("r1:"):
        return os.path.join(ENV, "build_r1_frozen", s[3:], "Vsim_top")
    return os.path.join(ENV, "build", s, "Vsim_top")


def run(exe, hexf, xlen, work):
    n = len(list(cases(xlen)))
    xb = xlen // 8
    sig = os.path.join(work, "sig_%d.txt" % abs(hash(exe)))
    out = subprocess.run([exe, "+HEX=" + hexf, "+SIG_BEGIN=%x" % SIG,
                          "+SIG_END=%x" % (SIG + n * xb), "+SIG_FILE=" + sig,
                          "+MAX_CYCLES=5000000"], capture_output=True, text=True).stdout
    words = [int(l, 16) for l in open(sig)] if os.path.exists(sig) else []
    if xb == 8:
        words = [words[k] | (words[k + 1] << 32) for k in range(0, len(words), 2)]
    return "HALT" in out, words


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlen", type=int, choices=(32, 64), required=True)
    ap.add_argument("--isa", choices=("im", "i"), default="im",
                    help="i: build for RV32I/RV64I and drop the mul/div stallers (reference: the I 5-stage core)")
    ap.add_argument("sims", nargs="+")
    args = ap.parse_args()
    global ISA
    ISA = args.isa
    work = tempfile.mkdtemp(prefix="rom_load_")
    hexf = build(args.xlen, work)
    cl = list(cases(args.xlen))
    exp = [expected(args.xlen, size, signed, off) for _op, size, signed, off, _s, _g in cl]
    ref_name = "socs_RV%d%s_5SP" % (args.xlen, ISA.upper())
    ok, ref = run(sim_path("r1:" + ref_name), hexf, args.xlen, work)
    assert ok, "reference did not halt"
    print("%d cases; reference %s vs table: %s" % (len(cl), ref_name,
          "ok" if ref == exp else "%d differ" % sum(r != e for r, e in zip(ref, exp))))
    fails = 0
    for s in args.sims:
        halted, got = run(sim_path(s), hexf, args.xlen, work)
        bad = [(c, g, e) for c, g, e in zip(cl, got, exp) if g != e]
        print("%-28s %s  %d/%d loads correct" % (s, "halt" if halted else "TIMEOUT",
                                                len(cl) - len(bad), len(cl)))
        by = {}
        for (op, _sz, _sg, off, st, gap), g, e in bad:
            by.setdefault(st, []).append("%s+%d/gap%d got 0x%x" % (op, off, gap, g))
        for k, v in by.items():
            print("      %-5s %3d: %s%s" % (k, len(v), ", ".join(v[:5]), " ..." if len(v) > 5 else ""))
        fails += bool(bad) or not halted
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
