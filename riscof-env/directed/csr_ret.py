#!/usr/bin/env python3
"""Directed regression test: a CSR instruction in the shadow of a redirect.

Defect D2 (paper V-D).  In the Embench and CoreMark timing harness, the `ret`
of start_trigger is lost and execution falls into stop_trigger, whose first
instruction is `csrr a0, mcycle`.  The paper describes it as "a return that
closely follows a CSR read".  Reproduction shows that the trigger is the CSR
instruction *behind* the redirect, on the wrong path: its CSR access is
started from ID although ID is about to be squashed, csr_ready drops,
pc_stall rises, and PC_Controller discards the redirect issued in the same
cycle.  With an ordinary instruction in that slot the same code is correct.

Sweep:
  shadow  addi | csrr_mcycle | csrr_minstret | csrrs_mscratch
          (the instruction placed directly after the redirect, i.e. on the
           wrong path; executing it counts as a fall-through)
  kind    ret | jalr | jal | beq_taken | bne_mispredict
          (bne_mispredict: a branch that is taken while the predictor, driven
           to strongly-not-taken just before, predicts not taken)
  pre     plain | csrr_before | stores_before
          (context in front of the redirect: nothing, a CSR read 0-4 slots
           earlier, or two stores as in the harness)
  gap     0..4 instructions between the context and the redirect
  depth   0..3 ordinary instructions between the redirect and the shadow
          instruction (deeper pipelines resolve the redirect later, so the
          wrong-path CSR access can sit further behind it)

Each case calls a small function ITER times.  The function's redirect must
skip the shadow slot; the shadow and everything after it is a "trap" that
adds 1 to s11.  A correct core ends each case with s10 == ITER, s11 == 0.
The expected values are analytical; the 5-stage cores carry D2 themselves.

Usage:
    directed/csr_ret.py --xlen 32|64 SIM [SIM ...]
        SIM: path to a Vsim_top, a build/ dir name, or r1:<dir> for build_r1_frozen/
"""
import argparse
import os
import subprocess
import sys
import tempfile

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREFIX = "riscv64-unknown-elf-"
SIG = 0x10000100
SCRATCH = 0x10007000   # clear of the signature (RV64: up to 0x10004C00)
ITER = 4
SHADOWS = {"addi": "addi t6, t6, 1", "csrr_mcycle": "csrr t6, mcycle",
           "csrr_minstret": "csrr t6, minstret", "csrrs_mscratch": "csrrs t6, mscratch, x0"}
KINDS = ["ret", "jalr", "jal", "beq_taken", "bne_mispredict"]
PRES = ["plain", "csrr_before", "stores_before"]
GAPS = range(5)
DEPTHS = range(4)


def cases():
    for shadow in SHADOWS:
        for kind in KINDS:
            for pre in PRES:
                for gap in GAPS:
                    for depth in DEPTHS:
                        yield shadow, kind, pre, gap, depth


def gen(xlen):
    sreg = "sd" if xlen == 64 else "sw"
    xb = xlen // 8
    n5 = "nop; nop; nop; nop; nop"
    main = [".section .text.init", ".globl _start", "_start:",
            "    li s0, 0x%x" % SIG, "    li s1, 0x%x" % SCRATCH, "    li s2, 1", "    " + n5]
    funcs = []
    for i, (shadow, kind, pre, gap, depth) in enumerate(cases()):
        F = "f%d" % i
        main += ["    li s10, 0", "    li s11, 0", "    li t4, %d" % ITER,
                 "c%d_loop:" % i, "    jal ra, %s" % F, "    addi s10, s10, 1",
                 "    addi t4, t4, -1", "    bnez t4, c%d_loop" % i, "    " + n5,
                 "    %s s10, 0(s0)" % sreg, "    %s s11, %d(s0)" % (sreg, xb),
                 "    addi s0, s0, %d" % (2 * xb)]
        body = ["    .balign 16", "%s:" % F]
        if kind == "bne_mispredict":
            # drive the global 2-bit counter to strongly-not-taken
            body += ["    bne x0, x0, %s_x" % F] * 3
        if pre == "csrr_before":
            body += ["    csrr t0, mcycle"]
        elif pre == "stores_before":
            body += ["    %s t0, 0(s1)" % sreg, "    %s t1, 8(s1)" % sreg]
        body += ["    addi t5, x0, %d" % k for k in range(gap)]
        redirect = {"ret": "ret", "jalr": "jalr x0, 0(ra)", "jal": "j %s_out" % F,
                    "beq_taken": "beq x0, x0, %s_out" % F,
                    "bne_mispredict": "bne s2, x0, %s_out" % F}[kind]
        # wrong path from here: `depth` fillers, the shadow instruction, then
        # the fall-through counter (reached only if the redirect was lost)
        body += ["    " + redirect] + ["    addi t6, t6, 1"] * depth
        body += ["    " + SHADOWS[shadow], "    addi s11, s11, 1", "    ret"]
        body += ["%s_out:" % F, "%s_x:" % F, "    ret"]
        funcs += body
    main += ["    " + n5, "    li t0, 0x10010000", "    li t1, 1", "    sw t1, 0(t0)", "1:  j 1b"]
    return "\n".join(main + funcs) + "\n"


def build(xlen, work):
    src, elf, binf, hexf = (os.path.join(work, "csr_ret%d.%s" % (xlen, e))
                            for e in ("S", "elf", "bin", "hex"))
    open(src, "w").write(gen(xlen))
    march, mabi = ("rv64i_zicsr", "lp64") if xlen == 64 else ("rv32i_zicsr", "ilp32")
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
    n = len(list(cases()))
    xb = xlen // 8
    sig = os.path.join(work, "sig_%d.txt" % abs(hash(exe)))
    if os.path.exists(sig):
        os.remove(sig)
    out = subprocess.run([exe, "+HEX=" + hexf, "+SIG_BEGIN=%x" % SIG,
                          "+SIG_END=%x" % (SIG + 2 * n * xb), "+SIG_FILE=" + sig,
                          "+MAX_CYCLES=5000000"], capture_output=True, text=True).stdout
    words = [int(l, 16) for l in open(sig)] if os.path.exists(sig) else []
    if xb == 8:
        words = [words[k] | (words[k + 1] << 32) for k in range(0, len(words), 2)]
    return "HALT" in out, [tuple(words[2 * i:2 * i + 2]) for i in range(n)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlen", type=int, choices=(32, 64), required=True)
    ap.add_argument("--csv", help="write every case of every simulator here")
    ap.add_argument("sims", nargs="+")
    args = ap.parse_args()
    rows = []
    work = tempfile.mkdtemp(prefix="csr_ret_")
    hexf = build(args.xlen, work)
    cl = list(cases())
    fails = 0
    print("%d cases (expected per case: returned %d, fall-through 0)" % (len(cl), ITER))
    for s in args.sims:
        halted, got = run(sim_path(s), hexf, args.xlen, work)
        bad = [(c, g) for c, g in zip(cl, got) if g != (ITER, 0)]
        for c, g in zip(cl, got):
            rows.append((s,) + c + (g[0] if g else "", g[1] if g else "", g == (ITER, 0)))
        print("%-28s %s  %d/%d cases correct" % (s, "halt" if halted else "TIMEOUT",
                                               len(cl) - len(bad), len(cl)))
        by = {}
        for (shadow, kind, pre, gap, depth), g in bad:
            by.setdefault("%s / %s / depth %d" % (shadow, kind, depth), []).append(
                "%s-g%d:%d/%d" % (pre, gap, g[0], g[1]) if g else "%s-g%d:none" % (pre, gap))
        for k in sorted(by):
            v = by[k]
            print("      %-42s %2d: %s%s" % (k, len(v), ", ".join(v[:5]), " ..." if len(v) > 5 else ""))
        fails += bool(bad) or not halted
    if args.csv:
        import csv
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["sim", "shadow", "kind", "pre", "gap", "depth", "returned", "fallthrough", "ok"])
            w.writerows(rows)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
