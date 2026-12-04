#!/usr/bin/env python3
"""Directed regression test: trap entry and return with `mret` (N3, N11, N12, N13).

A spec-style M-mode handler reads mcause, advances mepc past the trapping
instruction, writes it back with `csrw mepc`, and returns with `mret`.  The
privileged spec requires:

  * `mret` jumps to mepc exactly                       (R1: mepc + 4, N3)
  * no instruction behind `mret` executes              (R1: 1-4 do, N11)
  * `mret` uses the mepc written by an earlier `csrw`,
    however close                                      (R1: stale or 0, N12)

Sweep:
  trap     ecall | lh_mis | sw_mis   (misaligned LH/SW trap precisely on all
                                      16 variants when no dependent branch
                                      follows; see N4 for that case)
  gap      0..5 NOPs between the handler's `csrw mepc` and `mret`
  variant  plain | csr_after   (csr_after: a `csrw mscratch` sits between
                                `csrw mepc` and the gap, so another CSR write
                                is in flight when `mret` starts)

Each case presets s4 = 0, s5 = 0, a6 = 0, a7 = 0x5A, executes the trapping
instruction, followed by `addi s4, s4, 1` and `addi s4, s4, 16`, and stores
s4, s5, a6, a7 and a5.  The handler copies mcause into a6 and the mepc it
received into a5 (stored relative to the trapping instruction's address),
and has four `addi s5, s5, 1` behind its `mret`.  Each case reloads its own
signature pointer, so one bad return cannot shift the cases after it.  A
correct core gives, for every case,

  s4 = 17 (both markers once), s5 = 0, a6 = mcause (11 / 4 / 6), a7 = 0x5A
  (the misaligned load did not write rd), a5 = 0 (mepc = the trapping
  instruction).

Wrong-path group (N13): an `ecall` or `mret` placed 0-2 instructions behind
a redirect (`j`, `jalr`, taken `beq`) is squashed and must have no effect:
no handler entry, no return, and the redirect must be taken.  These cases
expect s4 = 17, s5 = 0, a6 = 0, a7 = 0x5A, a5 = 0.  (R1: 5SP correct; 6SP
enters the handler; 7SP and deeper lose the redirect.)

Grading.  The ecall and wrong-path groups must pass.  The misaligned group
(lh_mis, sw_mis) also depends on misaligned-trap *entry*, which is disclosed
as best effort (D5/N4): on R1, 8SP and 8SP_withoutOpt lose a misaligned LH
trap, and 8SP_withoutOpt reports mepc + 4 for a misaligned SW.  That group is
reported per variant but does not set the exit status.

The expected values are analytical; no variant is a reference.

Usage:
    directed/trap_ret.py --xlen 32|64 [--group all|trap|wp] [--csv FILE] SIM [SIM ...]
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
SCRATCH = 0x10007000
TRAPS = {"ecall": ("ecall", 11), "lh_mis": ("lh a7, 1(s1)", 4), "sw_mis": ("sw a7, 2(s1)", 6)}
GAPS = range(6)
VARIANTS = ["plain", "csr_after"]
WORDS = 5
N5 = "nop; nop; nop; nop; nop"


REDIRECTS = {"j": "j {L}", "jalr": "jalr x0, 0(t3)", "beq": "beq x0, x0, {L}"}
WP_ENVS = ["ecall", "mret"]
WP_DEPTHS = range(3)


GROUP = "all"


def cases():
    for trap in (TRAPS if GROUP in ("all", "trap") else ()):
        for gap in GAPS:
            for variant in VARIANTS:
                yield trap, gap, variant
    for redir in (REDIRECTS if GROUP in ("all", "wp") else ()):
        for env in WP_ENVS:
            for depth in WP_DEPTHS:
                yield "wp_%s_%s" % (redir, env), depth, "-"


def expected(case):
    if case[0].startswith("wp_"):
        return (17, 0, 0, 0x5A, 0)
    return (17, 0, TRAPS[case[0]][1], 0x5A, 0)


def gen(xlen):
    sreg = "sd" if xlen == 64 else "sw"
    xb = xlen // 8
    main = [".section .text.init", ".globl _start", "_start:",
            "    li s0, 0x%x" % SIG, "    li s1, 0x%x" % SCRATCH, "    " + N5]
    handlers = []
    for gap in GAPS:
        for variant in VARIANTS:
            h = "h_g%d_%s" % (gap, variant)
            handlers += ["    .balign 4", "%s:" % h,
                         "    csrr a6, mcause", "    csrr t2, mepc", "    " + N5,
                         "    mv a5, t2",
                         "    addi t2, t2, 4", "    " + N5,
                         "    csrw mepc, t2"]
            if variant == "csr_after":
                handlers += ["    " + N5, "    csrw mscratch, t2"]
            handlers += ["    nop"] * gap
            handlers += ["    mret"] + ["    addi s5, s5, 1"] * 4 + ["    j dead"]
    for i, (trap, gap, variant) in enumerate(cases()):
        if trap.startswith("wp_"):
            _, redir, env = trap.split("_")
            L = "w%d" % i
            main += ["    li s0, 0x%x" % (SIG + i * WORDS * xb),
                     "    la t0, h_g5_plain", "    " + N5, "    csrw mtvec, t0", "    " + N5,
                     "    li s4, 0", "    li s5, 0", "    li a6, 0", "    li a7, 0x5A", "    li a5, 0",
                     "    la t3, %s" % L, "    " + N5,
                     "    " + REDIRECTS[redir].format(L=L)]
            main += ["    addi s5, s5, 1"] * gap + ["    " + env, "    addi s5, s5, 1"]
            main += ["%s: addi s4, s4, 1" % L, "    addi s4, s4, 16", "    " + N5]
            main += ["    %s %s, %d(s0)" % (sreg, r, k * xb)
                     for k, r in enumerate(("s4", "s5", "a6", "a7", "a5"))]
            continue
        main += ["    li s0, 0x%x" % (SIG + i * WORDS * xb),
                 "    la t0, h_g%d_%s" % (gap, variant), "    " + N5,
                 "    csrw mtvec, t0", "    " + N5,
                 "    li s4, 0", "    li s5, 0", "    li a6, 0", "    li a7, 0x5A", "    li a5, -1",
                 "    " + N5,
                 "t%d:  " % i + TRAPS[trap][0],
                 "    addi s4, s4, 1", "    addi s4, s4, 16", "    " + N5,
                 "    la t3, t%d" % i, "    sub a5, a5, t3", "    " + N5]
        main += ["    %s %s, %d(s0)" % (sreg, r, k * xb)
                 for k, r in enumerate(("s4", "s5", "a6", "a7", "a5"))]
    main += ["    " + N5, "    li t0, 0x10010000", "    li t1, 1", "    sw t1, 0(t0)", "1:  j 1b"]
    # a handler that never returns ends the run with code 3
    dead = ["dead:", "    " + N5, "    li t0, 0x10010000", "    li t1, 3", "    sw t1, 0(t0)", "2:  j 2b"]
    return "\n".join(main + handlers + dead) + "\n"


def build(xlen, work):
    src, elf, binf, hexf = (os.path.join(work, "trap_ret%d.%s" % (xlen, e))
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
                          "+SIG_END=%x" % (SIG + WORDS * n * xb), "+SIG_FILE=" + sig,
                          "+MAX_CYCLES=2000000"], capture_output=True, text=True).stdout
    words = [int(l, 16) for l in open(sig)] if os.path.exists(sig) else []
    if xb == 8:
        words = [words[k] | (words[k + 1] << 32) for k in range(0, len(words), 2)]
    code = None
    for tok in out.split():
        if tok.startswith("code="):
            code = int(tok[5:], 16)
    return code, [tuple(words[WORDS * i:WORDS * i + WORDS]) for i in range(n)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlen", type=int, choices=(32, 64), required=True)
    ap.add_argument("--csv", help="write every case of every simulator here")
    ap.add_argument("--group", choices=("all", "trap", "wp"), default="all",
                    help="trap: trap entry/return only; wp: wrong-path ecall/mret only")
    ap.add_argument("sims", nargs="+")
    args = ap.parse_args()
    global GROUP
    GROUP = args.group
    work = tempfile.mkdtemp(prefix="trap_ret_")
    hexf = build(args.xlen, work)
    cl = list(cases())
    rows, fails = [], 0
    print("%d cases (expected per case: s4=17 s5=0 a6=mcause a7=0x5a mepc-trap=0)" % len(cl))
    for s in args.sims:
        code, got = run(sim_path(s), hexf, args.xlen, work)
        ok = [g == expected(c) for c, g in zip(cl, got)]
        for c, g, k in zip(cl, got, ok):
            rows.append((s,) + c + tuple("0x%x" % v for v in g) + (k,))
        end = {1: "halt", 3: "DEAD (handler fell through)"}.get(code, "TIMEOUT" if code is None else "code=%d" % code)
        grp = lambda c: "misaligned" if c[0] in ("lh_mis", "sw_mis") else "graded"  # noqa: E731
        n_g = sum(1 for c in cl if grp(c) == "graded")
        ok_g = sum(k for c, k in zip(cl, ok) if grp(c) == "graded")
        ok_m = sum(k for c, k in zip(cl, ok) if grp(c) == "misaligned")
        print("%-30s %-28s %d/%d graded (ecall + wrong-path), misaligned %d/%d (informative)"
              % (s, end, ok_g, n_g, ok_m, len(cl) - n_g))
        by = {}
        for c, g, k in zip(cl, got, ok):
            if not k:
                by.setdefault(("s4=%d s5=%d a6=%d a7=0x%x mepc%+d" % (g[:4] + (g[4] - (1 << args.xlen) if g[4] >> (args.xlen - 1) else g[4],)))
                              if len(g) == WORDS else "no data", []).append(
                    "%s/g%d/%s" % c)
        for key in sorted(by):
            v = by[key]
            print("      %-34s %2d: %s%s" % (key, len(v), ", ".join(v[:4]), " ..." if len(v) > 4 else ""))
        fails += ok_g != n_g or len(got) < len(cl) or code != 1
    if args.csv:
        import csv
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["sim", "trap", "gap", "variant", "s4", "s5", "a6", "a7", "mepc_minus_trap", "ok"])
            w.writerows(rows)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
