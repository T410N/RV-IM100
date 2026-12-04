#!/usr/bin/env python3
"""AAPG, DUT versus the 5-stage reference on the identical ROM image (paper Table III).

Every program of the ISA pool is run on each candidate simulator and on the
frozen R1 5-stage simulator of the same ISA, from the same dut.hex, and the
signature regions are compared word for word.  Both sides execute the same
binary at the same addresses, so no word is link-address dependent (R1 T12).
A run that hits the cycle limit is reported as TIMEOUT and not compared.

Usage:
    directed/aapg_vs_ref.py --pool rv64im SIM [SIM ...]
        SIM is a path to a Vsim_top, or a build dir name under build/ or
        build_r1_frozen/ (e.g. exp_m8, socs_RV64IM_8SP, r1:socs_RV64IM_8SP)
"""
import argparse
import concurrent.futures as cf
import os
import subprocess
import sys

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REF = {"rv32im": "socs_RV32IM_5SP", "rv32i": "socs_RV32I_5SP",
       "rv64im": "socs_RV64IM_5SP", "rv64i": "socs_RV64I_5SP"}
MAX_CYCLES = 20_000_000


def sim_path(s):
    if os.path.isfile(s):
        return os.path.abspath(s)
    if s.startswith("r1:"):
        return os.path.join(ENV, "build_r1_frozen", s[3:], "Vsim_top")
    return os.path.join(ENV, "build", s, "Vsim_top")


def programs(pool):
    d = os.path.join(ENV, "build_r1_frozen", REF[pool], "aapg")
    if not os.path.isdir(d):
        d = os.path.join(ENV, "build", REF[pool], "aapg")
    out = []
    for name in sorted(os.listdir(d)):
        elf, hexf = (os.path.join(d, name, f) for f in ("dut.elf", "dut.hex"))
        if not os.path.isfile(hexf):
            continue
        sym = {}
        for line in subprocess.check_output(["riscv64-unknown-elf-nm", elf], text=True).splitlines():
            p = line.split()
            if len(p) == 3:
                sym[p[2]] = p[0]
        out.append((name, hexf, sym["begin_signature"], sym["end_signature"]))
    return out


def run(exe, prog, tag):
    name, hexf, b, e = prog
    sig = os.path.join(os.environ.get("TMPDIR", "/tmp"), "aapgref_%d_%s_%s.sig" % (os.getpid(), tag, name))
    r = subprocess.run([exe, "+HEX=" + hexf, "+SIG_BEGIN=" + b, "+SIG_END=" + e,
                        "+SIG_FILE=" + sig, "+MAX_CYCLES=%d" % MAX_CYCLES],
                       capture_output=True, text=True, timeout=1800)
    words = open(sig).read().split() if os.path.exists(sig) else None
    if os.path.exists(sig):
        os.remove(sig)
    return "TIMEOUT" in r.stdout, words


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", required=True, choices=sorted(REF))
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("sims", nargs="+")
    args = ap.parse_args()
    progs = programs(args.pool)
    ref_exe = sim_path("r1:" + REF[args.pool])
    with cf.ThreadPoolExecutor(args.jobs) as ex:
        ref = dict(zip([p[0] for p in progs], ex.map(lambda p: run(ref_exe, p, "ref"), progs)))
        for s in args.sims:
            exe = sim_path(s)
            res = list(ex.map(lambda p: run(exe, p, "dut"), progs))
            n = {"MATCH": 0, "DIFF": 0, "TIMEOUT": 0}
            detail = []
            for p, (to, words) in zip(progs, res):
                rto, rwords = ref[p[0]]
                if rto:
                    st = "REF-TIMEOUT"
                elif to:
                    st = "TIMEOUT"
                elif words == rwords:
                    st = "MATCH"
                else:
                    k = sum(a != b for a, b in zip(words or [], rwords)) + abs(len(words or []) - len(rwords))
                    st = "DIFF"
                    detail.append("%s: %d words differ" % (p[0], k))
                n[st] = n.get(st, 0) + 1
                if st == "TIMEOUT":
                    detail.append("%s: timeout" % p[0])
            print("%-28s match %2d/%d   diff %d   timeout %d"
                  % (s, n["MATCH"], len(progs), n["DIFF"], n["TIMEOUT"]))
            for d in detail:
                print("      " + d)


if __name__ == "__main__":
    sys.exit(main())
