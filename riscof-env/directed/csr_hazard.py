#!/usr/bin/env python3
"""Directed characterization test: data hazards on CSR instructions (N5).

The R1 RISCOF bring-up found that `la t0, X` directly followed by
`csrw mtvec, t0` writes a stale t0 on the deeper pipelines, and the test
harnesses pad CSR accesses with NOPs since.  This test measures the hazard
on every variant without changing any RTL.  The target CSR is mepc (fully
writable on all 16; no trap is taken, so its value is free to use).

Groups:
  write    a producer writes t0, d NOPs (0..4) follow, then
           csrrw/csrrs/csrrc a1, mepc, t0.  t0 holds a distinct STALE value
           before the producer, so a missing interlock shows as the STALE
           result.  Producers: alu (addi), load (lw), mul (IM variants).
           Checks the new mepc (read back after padding) and a1 (old mepc).
           Producer li is the lui + addi pair; group write_la uses la
           (auipc + addi), the sequence of the R1 report, with csrrw.
  csr_raw  csrw mepc, t1 (t1 padded), d NOPs (0..7), csrr a0, mepc:
           CSR-to-CSR read after write.
  trap_vec csrw mtvec, t1 (from h_old to h_new), d NOPs, ecall: the trap
           must enter h_new (a1 = 2), not h_old (a1 = 1).
  read     csrr a0, mepc (mepc padded), d NOPs, then a consumer of a0:
           alu (addi a1, a0, 1), store (sw a0), branch (beq a0, s6).

Each case reloads its own signature pointer and stores two words.  The
expected values are analytical; no variant is a reference.

Usage:
    directed/csr_hazard.py --xlen 32|64 [--csr mepc|mtvec] [--csv FILE] SIM [SIM ...]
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
N5 = "nop; nop; nop; nop; nop"
DISTS = range(5)
INIT, NEW, STALE = 0x3C3C3C3C, 0x12345678, 0x0000FFFF
OPS = {"csrrw": lambda o, n: n, "csrrs": lambda o, n: o | n, "csrrc": lambda o, n: o & ~n}
PRODUCERS = {"alu": "addi t0, t1, 0", "load": "lw t0, 0(s1)", "mul": "mul t0, t1, t2",
             "li": "li t0, 0x%x" % NEW}          # lui + addi: a two-instruction chain
RAW_DISTS = range(8)
CONSUMERS = ["alu", "store", "branch"]


def cases(has_m, csr="mepc"):
    for op in OPS:
        for p in PRODUCERS:
            if p == "mul" and not has_m:
                continue
            for d in DISTS:
                yield ("write", op, p, d)
    for d in DISTS:                               # auipc + addi, as in the R1 report
        yield ("write_la", "csrrw", "la", d)
    for d in RAW_DISTS:
        yield ("csr_raw", "csrw", "-", d)
    for d in (RAW_DISTS if csr == "mepc" else ()):    # trap_vec rewrites mtvec itself
        yield ("trap_vec", "csrw", "ecall", d)
    for c in CONSUMERS:
        for d in DISTS:
            yield ("read", "csrr", c, d)


def expected(case):
    g, op, p, d = case
    if g == "write":
        return (OPS[op](INIT, NEW) & 0xFFFFFFFF, INIT)
    if g == "csr_raw":
        return (NEW, 0)
    if g == "write_la":
        return (0, INIT)
    if g == "trap_vec":
        return (0, 2)
    return (INIT, {"alu": INIT + 1, "store": INIT, "branch": 1}[p])


def gen(xlen, has_m, csr="mepc"):
    sreg = "sd" if xlen == 64 else "sw"
    xb = xlen // 8
    a = [".section .text.init", ".globl _start", "_start:",
         "    li s1, 0x%x" % SCRATCH, "    li t1, 0x%x" % NEW, "    sw t1, 0(s1)", "    " + N5]
    for i, (g, op, p, d) in enumerate(cases(has_m, csr)):
        a += ["    li s0, 0x%x" % (SIG + i * 2 * xb), "    li a0, 0", "    li a1, 0",
              "    li t2, 0x%x" % INIT, "    " + N5, "    csrw {C}, t2", "    " + N5]
        if g == "write":
            a += ["    li t0, 0x%x" % STALE, "    li t1, 0x%x" % NEW, "    li t2, 1", "    " + N5,
                  "    " + PRODUCERS[p]] + ["    nop"] * d + ["    %s a1, {C}, t0" % op,
                  "    " + N5, "    csrr a0, {C}", "    " + N5]
        elif g == "write_la":
            a += ["    li t0, 0x%x" % STALE, "    " + N5, "    la t0, a%d" % i] + ["    nop"] * d + \
                 ["    csrrw a1, {C}, t0", "    " + N5, "    csrr a0, {C}", "    " + N5,
                  "a%d: la t3, a%d" % (i, i), "    " + N5, "    sub a0, a0, t3"]
        elif g == "trap_vec":
            a += ["    la t0, h_old", "    " + N5, "    csrw mtvec, t0", "    " + N5,
                  "    la t1, h_new", "    " + N5, "    csrw mtvec, t1"] + ["    nop"] * d + \
                 ["    ecall", "    " + N5]
        elif g == "csr_raw":
            a += ["    li t1, 0x%x" % NEW, "    " + N5, "    csrw {C}, t1"] + ["    nop"] * d + \
                 ["    csrr a0, {C}", "    " + N5]
        else:
            a += ["    li s6, 0x%x" % INIT, "    sw x0, 8(s1)", "    " + N5, "    csrr a0, {C}"] + ["    nop"] * d
            if p == "alu":
                a += ["    addi a1, a0, 1", "    " + N5]
            elif p == "store":
                a += ["    sw a0, 8(s1)", "    " + N5, "    lw a1, 8(s1)", "    " + N5]
            else:
                a += ["    beq a0, s6, r%d" % i, "    j q%d" % i, "r%d: li a1, 1" % i, "q%d: " % i + N5]
        a += ["    %s a0, 0(s0)" % sreg, "    %s a1, %d(s0)" % (sreg, xb)]
    a += ["    " + N5, "    li t0, 0x10010000", "    li t1, 1", "    sw t1, 0(t0)", "1:  j 1b"]
    for h, mark in (("h_old", 1), ("h_new", 2)):
        a += ["    .balign 4", "%s: li a1, %d" % (h, mark), "    csrr t2, mepc", "    " + N5,
              "    addi t2, t2, 4", "    " + N5, "    csrw mepc, t2", "    " + N5, "    mret"]
    return "\n".join(a).replace("{C}", csr) + "\n"


def build(xlen, has_m, work, csr="mepc"):
    tag = "%d%s" % (xlen, "m" if has_m else "")
    src, elf, binf, hexf = (os.path.join(work, "csr_hazard%s.%s" % (tag, e)) for e in ("S", "elf", "bin", "hex"))
    open(src, "w").write(gen(xlen, has_m, csr))
    isa = "rv%di%s_zicsr" % (xlen, "m" if has_m else "")
    mabi = "lp64" if xlen == 64 else "ilp32"
    subprocess.check_call([PREFIX + "gcc", "-march=" + isa, "-mabi=" + mabi, "-nostdlib", "-nostartfiles",
                           "-T", os.path.join(ENV, "plugins/rv_im100/env/link.ld"), src, "-o", elf])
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


def run(exe, hexf, n, xlen, work):
    xb = xlen // 8
    sig = os.path.join(work, "sig_%d.txt" % abs(hash(exe)))
    if os.path.exists(sig):
        os.remove(sig)
    out = subprocess.run([exe, "+HEX=" + hexf, "+SIG_BEGIN=%x" % SIG, "+SIG_END=%x" % (SIG + 2 * n * xb),
                          "+SIG_FILE=" + sig, "+MAX_CYCLES=2000000"], capture_output=True, text=True).stdout
    w = [int(l, 16) for l in open(sig)] if os.path.exists(sig) else []
    if xb == 8:
        w = [w[k] | (w[k + 1] << 32) for k in range(0, len(w), 2)]
    code = None
    for tok in out.split():
        if tok.startswith("code="):
            code = int(tok[5:], 16)
    return code, [tuple(v & 0xFFFFFFFF for v in w[2 * i:2 * i + 2]) for i in range(n)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlen", type=int, choices=(32, 64), required=True)
    ap.add_argument("--csv")
    ap.add_argument("--csr", choices=("mepc", "mtvec"), default="mepc",
                    help="target CSR of the write/read/csr_raw groups (mtvec drops trap_vec)")
    ap.add_argument("sims", nargs="+")
    args = ap.parse_args()
    work = tempfile.mkdtemp(prefix="csr_hazard_")
    hexes = {m: build(args.xlen, m, work, args.csr) for m in (False, True)}
    rows, fails = [], 0
    names = {INIT: "INIT", NEW: "NEW", STALE: "STALE", OPS["csrrs"](INIT, NEW): "INIT|NEW",
             OPS["csrrc"](INIT, NEW) & 0xFFFFFFFF: "INIT&~NEW", OPS["csrrs"](INIT, STALE): "INIT|STALE",
             OPS["csrrc"](INIT, STALE) & 0xFFFFFFFF: "INIT&~STALE", INIT + 1: "INIT+1", 0: "0", 1: "1"}
    nm = lambda v: names.get(v, "0x%x" % v)  # noqa: E731
    for s in args.sims:
        has_m = "IM" in os.path.basename(s.rstrip("/")) or "IM" in s
        cl = list(cases(has_m, args.csr))
        code, got = run(sim_path(s), hexes[has_m], len(cl), args.xlen, work)
        ok = [g == expected(c) for c, g in zip(cl, got)]
        bad = [(c, g) for c, g, k in zip(cl, got, ok) if not k]
        end = "halt" if code == 1 else ("TIMEOUT" if code is None else "code=%d" % code)
        print("%-30s %-8s %d/%d" % (s, end, sum(ok), len(cl)))
        by = {}
        for c, g in bad:
            key = "%s %s %s" % c[:3]
            by.setdefault(key, []).append("d%d:%s" % (c[3], "/".join(nm(v) for v in g) if g else "-"))
        for k in by:
            exp = "/".join(nm(v) for v in expected([kk for kk in cl if "%s %s %s" % kk[:3] == k][0]))
            print("      %-26s expect %-16s got %s" % (k, exp, ", ".join(by[k])))
        for c, g, k in zip(cl, got, ok):
            rows.append((s,) + c + tuple("0x%x" % v for v in g) + (k,))
        fails += len(bad) > 0 or code != 1
    if args.csv:
        import csv
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["sim", "group", "op", "producer_or_consumer", "distance", "w0", "w1", "ok"])
            w.writerows(rows)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
