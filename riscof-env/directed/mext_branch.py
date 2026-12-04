#!/usr/bin/env python3
"""Directed regression test: M-extension instruction in ID while a branch is predicted taken.

Defect (R1 T6, AAPG non-termination): IF_IO_Register skips the squash behind a
predicted-taken branch while an M-extension instruction is in ID.  If the
prediction is correct, the sequential instruction behind the branch commits.

This test sweeps the fetch/decode alignment around that window instead of
relying on one delta-debugged program:

  for every M opcode of the ISA (MUL*, DIV*, REM*, and the W forms on RV64),
  every padding 0..7 NOPs (shifts the pattern against fetch alignment),
  every gap 0..3 independent ALU instructions between the M-op and the branch,
  and each branch kind:
    fwd_taken   forward branch, always taken      -> predicted taken once warm
    back_loop   backward loop-closing branch      -> taken N-1 times, then falls out
    fwd_alt     forward branch, taken on odd iterations -> mispredicts too

Each case runs ITER iterations.  The instruction in the fall-through slot of a
taken branch adds 1 to s11 (WRONG); the branch target adds 1 to s10 (HIT).  A
correct core ends every case with WRONG == 0 and HIT == the architectural
taken count.  The M-op results are accumulated too, so a dropped or doubled
M-op shows up.  Per case, the signature holds (HIT, WRONG, ACC).

The predictor is one global 2-bit counter, so before every case it is driven
to "strongly taken" with four taken branches.

Usage:
    directed/mext_branch.py --xlen 32|64 SIM [SIM ...]
        SIM: path to a Vsim_top, a build/ dir name, or r1:<dir> for build_r1_frozen/
    The frozen 5-stage core of the same ISA is run as the reference.
"""
import argparse
import os
import subprocess
import sys
import tempfile

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREFIX = "riscv64-unknown-elf-"
ITER = 6
SIG = 0x10000100

M32 = ["mul", "mulh", "mulhsu", "mulhu", "div", "divu", "rem", "remu"]
M64 = M32 + ["mulw", "divw", "divuw", "remw", "remuw"]
KINDS = ["fwd_taken", "back_loop", "fwd_alt"]
PADS = range(8)
GAPS = range(4)


def cases(xlen):
    for op in (M64 if xlen == 64 else M32):
        for kind in KINDS:
            for pad in PADS:
                for gap in GAPS:
                    yield op, kind, pad, gap


def expected_hits(kind):
    if kind == "fwd_taken":
        return ITER
    if kind == "back_loop":
        return ITER - 1          # the closing branch is taken ITER-1 times
    return ITER // 2             # fwd_alt: taken on odd iterations


def gen(xlen):
    sreg = "sd" if xlen == 64 else "sw"
    xb = xlen // 8
    n5 = "nop; nop; nop; nop; nop"
    a = [".section .text.init", ".globl _start", "_start:",
         "    li s0, 0x%x" % SIG,
         "    li a1, 0x7654321", "    li a2, 0x1d3",          # M operands, divisor non-zero
         "    " + n5]
    for i, (op, kind, pad, gap) in enumerate(cases(xlen)):
        L = "c%d" % i
        a += ["    li s10, 0", "    li s11, 0", "    li s9, 0", "    li t4, %d" % ITER,
              "    li t5, 0"]
        # warm the global counter to strongly taken
        for w in range(4):
            a += ["    beq x0, x0, %s_w%d" % (L, w), "    nop", "%s_w%d:" % (L, w)]
        a += ["    .balign 32"] + ["    nop"] * pad
        a += ["%s_loop:" % L, "    %s a0, a1, a2" % op]
        a += ["    addi t6, x0, %d" % k for k in range(gap)]
        if kind == "fwd_taken":
            a += ["    beq x0, x0, %s_tgt" % L,
                  "    addi s11, s11, 1",                     # wrong path
                  "%s_tgt:" % L, "    addi s10, s10, 1",
                  "    add s9, s9, a0", "    addi t4, t4, -1", "    bnez t4, %s_loop" % L]
        elif kind == "back_loop":
            # the M-op and gap sit directly before the loop-closing branch
            a = a[:-(gap + 1)]
            a += ["    addi t4, t4, -1", "    %s a0, a1, a2" % op]
            a += ["    addi t6, x0, %d" % k for k in range(gap)]
            a += ["    add s9, s9, a0",
                  "    bnez t4, %s_back" % L,
                  "    j %s_out" % L,
                  "%s_back:" % L, "    addi s10, s10, 1", "    j %s_loop" % L,
                  "%s_out:" % L]
            # fall-through after the final not-taken branch is legitimate; the
            # wrong-path detector here is the HIT count (a skipped target or a
            # committed fall-through changes it)
        else:  # fwd_alt
            a += ["    andi t3, t5, 1",
                  "    bnez t3, %s_tgt" % L,
                  "    j %s_nt" % L,
                  "%s_tgt:" % L, "    addi s10, s10, 1",
                  "%s_nt:" % L, "    add s9, s9, a0", "    addi t5, t5, 1",
                  "    addi t4, t4, -1", "    bnez t4, %s_loop" % L]
            # move the M-op/gap right before the data-dependent branch
            idx = a.index("%s_loop:" % L)
            body = a[idx + 1: idx + 2 + gap]
            del a[idx + 1: idx + 2 + gap]
            j = a.index("    bnez t3, %s_tgt" % L)
            a[j:j] = body
        a += ["    " + n5,
              "    %s s10, 0(s0)" % sreg,
              "    %s s11, %d(s0)" % (sreg, xb),
              "    %s s9, %d(s0)" % (sreg, 2 * xb),
              "    addi s0, s0, %d" % (3 * xb)]
    a += ["    " + n5, "    li t0, 0x10010000", "    li t1, 1", "    sw t1, 0(t0)", "1:  j 1b"]
    return "\n".join(a) + "\n"


def build(xlen, work):
    src, elf, binf, hexf = (os.path.join(work, "mext_branch%d.%s" % (xlen, e))
                            for e in ("S", "elf", "bin", "hex"))
    open(src, "w").write(gen(xlen))
    march, mabi = ("rv64im_zicsr", "lp64") if xlen == 64 else ("rv32im_zicsr", "ilp32")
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
    sig = os.path.join(work, "sig_%s.txt" % os.path.basename(os.path.dirname(exe)))
    out = subprocess.run([exe, "+HEX=" + hexf, "+SIG_BEGIN=%x" % SIG,
                          "+SIG_END=%x" % (SIG + 3 * n * xb), "+SIG_FILE=" + sig,
                          "+MAX_CYCLES=20000000"], capture_output=True, text=True).stdout
    words = [int(l, 16) for l in open(sig)] if os.path.exists(sig) else []
    vals = [words[k] | (words[k + 1] << 32) for k in range(0, len(words), 2)] if xb == 8 else words
    return ("HALT" in out), [tuple(vals[3 * i:3 * i + 3]) for i in range(n)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlen", type=int, choices=(32, 64), required=True)
    ap.add_argument("sims", nargs="+")
    args = ap.parse_args()
    work = tempfile.mkdtemp(prefix="mext_branch_")
    hexf = build(args.xlen, work)
    cl = list(cases(args.xlen))
    ref_name = "socs_RV%dIM_5SP" % args.xlen
    ok, ref = run(sim_path("r1:" + ref_name), hexf, args.xlen, work)
    assert ok, "reference did not halt"
    bad_ref = [c for c, r in zip(cl, ref) if r[0] != expected_hits(c[1]) or r[1] != 0]
    print("%d cases; reference %s self-check: %s" % (len(cl), ref_name,
          "ok" if not bad_ref else "%d FAIL" % len(bad_ref)))
    fails = 0
    for s in args.sims:
        halted, got = run(sim_path(s), hexf, args.xlen, work)
        wrong = [(c, g) for c, g, r in zip(cl, got, ref) if g != r]
        by = {}
        for (op, kind, pad, gap), g in wrong:
            by.setdefault(kind, []).append("%s/pad%d/gap%d%s" % (op, pad, gap,
                                           " wrong-path=%d" % g[1] if g[1] else ""))
        print("%-28s %s  %d/%d cases identical to the 5-stage reference"
              % (s, "halt" if halted else "TIMEOUT", len(cl) - len(wrong), len(cl)))
        for k, v in by.items():
            print("      %-10s %3d: %s%s" % (k, len(v), ", ".join(v[:6]), " ..." if len(v) > 6 else ""))
        fails += bool(wrong) or not halted
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
