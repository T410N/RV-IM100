#!/usr/bin/env python3
"""Directed regression test: misaligned loads and stores must trap and have no effect.

RV-IM100 does not support misaligned data accesses in hardware, so the
privileged spec requires every misaligned load to raise a load-address-misaligned
exception (mcause 4) and every misaligned store a store/AMO-address-misaligned
exception (mcause 6), with no architectural effect: the load's rd is not
written and the store does not reach memory.

The test is generated from one table (PROBES), so the expected signature is
derived from the same source as the program.  Aligned accesses of the same
widths act as controls and must NOT trap.

Usage:
    directed/ma_trap.py [--sim-root build] [--r1-mret] [variant ...]   # default: the 16 socs_* sims
        --r1-mret for simulators whose mret returns to mepc + 4 (R1, and builds before the N3 fix)
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREFIX = "riscv64-unknown-elf-"

D = 0x10000100      # load source: 16 bytes of known pattern
S = 0x10000180      # store target: 48 bytes of 0xa5
R = 0x10000200      # results: per load (value, mcause), per store (mcause)
SIG_BEGIN, SIG_END = 0x10000100, 0x10000400

D_WORDS = [0x44332211, 0x88776655, 0xccbbaa99, 0x00ffeedd]
S_LEN = 48
STORE_VAL = 0x5a5a5a5a5a5a5a5a

# (mnemonic, offset, xlen-set).  Misalignment is decided from the access size.
LOADS = [
    ("lh", 1, (32, 64)), ("lh", 3, (32, 64)), ("lhu", 5, (32, 64)),
    ("lw", 1, (32, 64)), ("lw", 2, (32, 64)), ("lw", 3, (32, 64)),
    ("lh", 2, (32, 64)), ("lw", 4, (32, 64)),                       # aligned controls
    ("ld", 1, (64,)), ("ld", 2, (64,)), ("ld", 4, (64,)), ("ld", 7, (64,)),
    ("lwu", 1, (64,)), ("lwu", 2, (64,)), ("lwu", 6, (64,)),
    ("ld", 8, (64,)), ("lwu", 4, (64,)),                            # aligned controls
]
STORES = [
    ("sh", 1, (32, 64)), ("sw", 6, (32, 64)), ("sh", 11, (32, 64)),
    ("sh", 14, (32, 64)), ("sw", 16, (32, 64)),                     # aligned controls
    ("sd", 20, (64,)), ("sd", 25, (64,)), ("sd", 34, (64,)),
    ("sd", 40, (64,)),                                              # aligned control
]
SIZE = {"lh": 2, "lhu": 2, "lw": 4, "lwu": 4, "ld": 8, "sh": 2, "sw": 4, "sd": 8}
SIGNED = {"lh": True, "lhu": False, "lw": True, "lwu": False, "ld": True}


def probes(xlen):
    return ([p for p in LOADS if xlen in p[2]], [p for p in STORES if xlen in p[2]])


R1_MRET = False      # set by --r1-mret: the simulators under test return to mepc + 4


def gen_asm(xlen):
    loads, stores = probes(xlen)
    sreg = "sd" if xlen == 64 else "sw"
    xb = xlen // 8
    nops = "nop; nop; nop; nop; nop"
    a = [".section .text.init", ".globl _start", "_start:",
         "    la t0, handler", "    csrw mtvec, t0", "    " + nops,
         "    li s0, 0x%x" % D, "    li s2, 0x%x" % S, "    li s1, 0x%x" % R]
    for i, w in enumerate(D_WORDS):
        a += ["    li t1, 0x%x" % w, "    sw t1, %d(s0)" % (4 * i)]
    a += ["    li t1, 0xa5a5a5a5"]
    a += ["    sw t1, %d(s2)" % o for o in range(0, S_LEN, 4)]
    a += ["    " + nops]
    # each probe passes its resume address in t4: the handler returns there, so
    # the test does not depend on the core recording a precise mepc (8SP does not)
    for k, (m, off, _) in enumerate(loads):
        a += ["    li a1, 0", "    li a0, 0", "    la t4, 7%03df" % k, "    " + nops,
              "    %s a0, %d(s0)" % (m, off), "7%03d:" % k, "    " + nops,
              "    %s a0, 0(s1)" % sreg, "    %s a1, %d(s1)" % (sreg, xb),
              "    addi s1, s1, %d" % (2 * xb)]
    a += ["    li t1, 0x%x" % (STORE_VAL & ((1 << xlen) - 1))] if xlen == 32 else \
         ["    li t1, 0x5a5a5a5a", "    slli t2, t1, 32", "    or t1, t1, t2"]
    for k, (m, off, _) in enumerate(stores):
        a += ["    li a1, 0", "    la t4, 8%03df" % k, "    " + nops, "    %s t1, %d(s2)" % (m, off),
              "8%03d:" % k, "    " + nops, "    %s a1, 0(s1)" % sreg, "    addi s1, s1, %d" % xb]
    a += ["    " + nops, "    li t0, 0x10010000", "    li t1, 1", "    sw t1, 0(t0)",
          "1:  j 1b",
          "    .align 4", "handler:",
          "    csrr a1, mcause", "    " + nops,
          # resume at the probe's label (t4); the R1 `mret` adds 4, the fixed one does not
          "    addi t3, t4, %d" % (-4 if R1_MRET else 0), "    " + nops, "    csrw mepc, t3", "    " + nops, "    mret"]
    return "\n".join(a) + "\n"


def expected(xlen):
    """Byte image of [SIG_BEGIN, SIG_END) after a correct run, plus per-probe labels."""
    loads, stores = probes(xlen)
    mem = bytearray(SIG_END - SIG_BEGIN)
    dbytes = b"".join(struct.pack("<I", w) for w in D_WORDS)
    mem[D - SIG_BEGIN:D - SIG_BEGIN + 16] = dbytes
    sbytes = bytearray(b"\xa5" * S_LEN)
    mask = (1 << xlen) - 1
    xb = xlen // 8
    res, labels = [], []
    for m, off, _ in loads:
        n = SIZE[m]
        if off % n:
            val, cause = 0, 4
        else:
            raw = int.from_bytes(dbytes[off:off + n], "little")
            if SIGNED[m] and raw >> (8 * n - 1):
                raw -= 1 << (8 * n)
            val, cause = raw & mask, 0
        res += [val, cause]
        labels += ["%s +%d value" % (m, off), "%s +%d mcause" % (m, off)]
    for m, off, _ in stores:
        n = SIZE[m]
        if off % n:
            cause = 6
        else:
            sbytes[off:off + n] = (STORE_VAL & ((1 << (8 * n)) - 1)).to_bytes(n, "little")
            cause = 0
        res.append(cause)
        labels.append("%s +%d mcause" % (m, off))
    mem[S - SIG_BEGIN:S - SIG_BEGIN + S_LEN] = sbytes
    for i, v in enumerate(res):
        o = R - SIG_BEGIN + i * xb
        mem[o:o + xb] = v.to_bytes(xb, "little")
    return bytes(mem), labels, len(res)


def build(xlen, work):
    src, elf, binf, hexf = (os.path.join(work, "ma_trap%d.%s" % (xlen, e))
                            for e in ("S", "elf", "bin", "hex"))
    with open(src, "w") as f:
        f.write(gen_asm(xlen))
    march, mabi = ("rv64i_zicsr", "lp64") if xlen == 64 else ("rv32i_zicsr", "ilp32")
    subprocess.check_call([PREFIX + "gcc", "-march=" + march, "-mabi=" + mabi, "-static",
                           "-mcmodel=medany", "-nostdlib", "-nostartfiles",
                           "-T", os.path.join(ENV, "plugins/rv_im100/env/link.ld"),
                           src, "-o", elf])
    subprocess.check_call([PREFIX + "objcopy", "-O", "binary", "-j", ".text.init", elf, binf])
    blob = open(binf, "rb").read()
    blob += b"\x00" * (-len(blob) % 4)
    with open(hexf, "w") as f:
        for i in range(0, len(blob), 4):
            f.write("%08x\n" % int.from_bytes(blob[i:i + 4], "little"))
    return hexf


def run(sim, hexf, work):
    sig = os.path.join(work, "sig_%d.txt" % os.getpid())
    if os.path.exists(sig):
        os.remove(sig)
    out = subprocess.run([sim, "+HEX=" + hexf, "+SIG_BEGIN=%x" % SIG_BEGIN,
                          "+SIG_END=%x" % SIG_END, "+SIG_FILE=" + sig, "+MAX_CYCLES=200000"],
                         capture_output=True, text=True, timeout=120).stdout
    status = "HALT" if "HALT" in out else "TIMEOUT"
    mem = bytearray()
    if os.path.exists(sig):
        for line in open(sig):
            mem += int(line.strip(), 16).to_bytes(4, "little")
    return status, bytes(mem)


def check(xlen, got, exp, labels, nres):
    xb = xlen // 8
    errs = []
    for i in range(nres):
        o = R - SIG_BEGIN + i * xb
        g, e = (int.from_bytes(x[o:o + xb], "little") for x in (got, exp))
        if g != e:
            errs.append("%-16s got 0x%x, expected 0x%x" % (labels[i], g, e))
    for base, name, n in ((D, "load source", 16), (S, "store target", S_LEN)):
        o = base - SIG_BEGIN
        for k in range(n):
            if got[o + k] != exp[o + k]:
                errs.append("%s byte +%d got 0x%02x, expected 0x%02x"
                            % (name, k, got[o + k], exp[o + k]))
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim-root", default=os.path.join(ENV, "build"))
    ap.add_argument("--r1-mret", action="store_true",
                    help="the simulators return to mepc + 4 (R1 and pre-N3 builds)")
    ap.add_argument("variants", nargs="*")
    args = ap.parse_args()
    global R1_MRET
    R1_MRET = args.r1_mret
    variants = args.variants or sorted(d for d in os.listdir(args.sim_root)
                                       if d.startswith("socs_"))
    work = tempfile.mkdtemp(prefix="ma_trap_")
    hexes = {x: build(x, work) for x in (32, 64)}
    fails = 0
    for v in variants:
        sim = os.path.join(args.sim_root, v, "Vsim_top")
        xlen = 64 if "RV64" in v else 32
        exp, labels, nres = expected(xlen)
        status, got = run(sim, hexes[xlen], work)
        errs = ["run ended in " + status] if status != "HALT" else check(xlen, got, exp, labels, nres)
        print("%-28s %s" % (v, "PASS" if not errs else "FAIL (%d)" % len(errs)))
        for e in errs:
            print("      " + e)
        fails += bool(errs)
    print("\n%d/%d variants pass" % (len(variants) - fails, len(variants)))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
