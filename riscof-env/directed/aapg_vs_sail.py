#!/usr/bin/env python3
"""AAPG, DUT versus Sail on the identical ELF (R2 step 3, independent ISS check).

Each AAPG program of the four ISA pools (the R1 pools, 20 per ISA) is run once on
Sail and once on every RV-IM100 variant of that ISA, and the signature regions
(register dump + memory the program wrote, 16 KB) are compared word for word.

Same binary, same addresses on both sides: Sail is configured with the SoC's
memory map (scripts/r2_sail_config.py -> aapg-env/sail020/), so dut.elf runs
unmodified -- no relinking for 0x80000000 and no address-offset correction.

Termination: the DUT testbench halts on the store to tohost (0x10010000).  Sail's
HTIF waits for the upper half of its 64-bit tohost after a single 32-bit write,
so Sail is stopped with --stop-at-pc at the instruction after that store.  Every
Sail run is traced and accepted only if its last executed instruction is that
store; a DUT run is compared only if it halted with code 1 (no TIMEOUT).

Usage:
    directed/aapg_vs_sail.py [--pools rv32i,rv32im,rv64i,rv64im] [--out DIR] [--jobs N]
        [--control]      also run the negative control (program k's Sail signature
                         against program k+1's DUT signature: must differ)
"""
import argparse
import concurrent.futures as cf
import csv
import os
import re
import subprocess
import sys
import tempfile

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SAIL = "/home/khwl/sail-riscv/build_sail020/c_emulator/sail_riscv_sim"
CFG = os.path.join(ENV, "aapg-env", "sail020", "sail_%s.json")
REF = {"rv32i": "socs_RV32I_5SP", "rv32im": "socs_RV32IM_5SP",
       "rv64i": "socs_RV64I_5SP", "rv64im": "socs_RV64IM_5SP"}
VARIANTS = {
    "rv32i": ["RV32I_5SP"], "rv64i": ["RV64I_5SP"],
    "rv32im": ["RV32IM_5SP", "RV32IM_6SP", "RV32IM_7SP", "RV32IM_7SP_BRAM", "RV32IM_7SP_BRAM_Opt",
               "RV32IM_8SP_withoutOpt", "RV32IM_8SP"],
    "rv64im": ["RV64IM_5SP", "RV64IM_6SP", "RV64IM_7SP", "RV64IM_7SP_BRAM", "RV64IM_7SP_BRAM_Opt",
               "RV64IM_8SP_withoutOpt", "RV64IM_8SP"],
}
MAX_CYCLES = 20_000_000
INST_LIMIT = 50_000_000
TOOL = "riscv64-unknown-elf-"


def symbols(elf):
    sym = {}
    for line in subprocess.check_output([TOOL + "nm", elf], text=True).splitlines():
        p = line.split()
        if len(p) == 3:
            sym[p[2]] = int(p[0], 16)
    return sym


def tohost_store(elf, sym):
    """Address of the store to tohost that follows write_tohost."""
    a = sym["write_tohost"]
    dis = subprocess.check_output([TOOL + "objdump", "-d", "--start-address=%#x" % a,
                                   "--stop-address=%#x" % (a + 64), elf], text=True)
    for line in dis.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+[0-9a-f]+\s+(s[bhwd])\s.*<tohost>", line)
        if m:
            return int(m[1], 16)
    raise RuntimeError("no store to tohost after write_tohost in " + elf)


def programs(pool):
    d = os.path.join(ENV, "build_r1_frozen", REF[pool], "aapg")
    out = []
    for name in sorted(os.listdir(d)):
        elf, hexf = (os.path.join(d, name, f) for f in ("dut.elf", "dut.hex"))
        if os.path.isfile(elf) and os.path.isfile(hexf):
            sym = symbols(elf)
            out.append(dict(pool=pool, name=name, elf=elf, hex=hexf, b=sym["begin_signature"],
                            e=sym["end_signature"], store=tohost_store(elf, sym)))
    return out


def words(path):
    return [w.lower().zfill(8) for w in open(path).read().split()] if os.path.exists(path) else None


def run_sail(p, out):
    sig = os.path.join(out, "sail", p["pool"], p["name"] + ".sig")
    os.makedirs(os.path.dirname(sig), exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".trace", delete=False) as t:
        trace = t.name
    try:
        r = subprocess.run([SAIL, "--config", CFG % p["pool"], "--test-signature", sig,
                            "--signature-granularity", "4", "--stop-at-pc", "%#x" % (p["store"] + 4),
                            "--inst-limit", str(INST_LIMIT), "--trace-instr", "--trace-output", trace,
                            p["elf"]], capture_output=True, text=True, timeout=1800)
        n, last = 0, ""
        with open(trace) as fh:
            for line in fh:
                if line.startswith("["):
                    n += 1
                    last = line
    finally:
        os.unlink(trace)
    m = re.match(r"\[\d+\] \[M\]: 0x([0-9A-Fa-f]+)", last)
    ok = r.returncode == 0 and m and int(m[1], 16) == p["store"]
    status = "HALT" if ok else ("INSTLIMIT" if n >= INST_LIMIT else "FAIL rc=%d last=%s" % (r.returncode, last.strip()[:60]))
    return dict(sail_status=status, sail_insns=n, sail_sig=sig)


def run_dut(p, variant, out):
    sig = os.path.join(out, "dut", variant, p["name"] + ".sig")
    os.makedirs(os.path.dirname(sig), exist_ok=True)
    if os.path.exists(sig):
        os.remove(sig)
    exe = os.path.join(ENV, "build", "socs_" + variant, "Vsim_top")
    r = subprocess.run([exe, "+HEX=" + p["hex"], "+SIG_BEGIN=%x" % p["b"], "+SIG_END=%x" % p["e"],
                        "+SIG_FILE=" + sig, "+MAX_CYCLES=%d" % MAX_CYCLES],
                       capture_output=True, text=True, timeout=1800)
    m = re.search(r"HALT cycles=(\d+) code=0x([0-9a-fA-F]+)", r.stdout + r.stderr)
    if m:
        status = "HALT" if int(m[2], 16) == 1 else "HALT code=0x" + m[2]
        cyc = int(m[1])
    else:
        status, cyc = ("TIMEOUT" if "TIMEOUT" in (r.stdout + r.stderr).upper() else "NOHALT rc=%d" % r.returncode), ""
    return dict(dut_status=status, dut_cycles=cyc, dut_sig=sig)


def compare(sa, du, base):
    if sa is None or du is None:
        return "NOSIG", 0, ""
    if len(sa) != len(du):
        return "LENGTH %d/%d" % (len(sa), len(du)), abs(len(sa) - len(du)), ""
    diff = [i for i, (a, b) in enumerate(zip(sa, du)) if a != b]
    return ("MATCH" if not diff else "DIFF"), len(diff), ("%#x" % (base + 4 * diff[0]) if diff else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pools", default="rv32i,rv32im,rv64i,rv64im")
    ap.add_argument("--out", default=os.path.join(ENV, "logs", "r2_stubfree", "pre_freeze", "aapg_sail"))
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--control", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    progs = [p for pool in a.pools.split(",") for p in programs(pool)]
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        sail = dict(zip([(p["pool"], p["name"]) for p in progs], ex.map(lambda p: run_sail(p, a.out), progs)))
        jobs = [(p, v) for p in progs for v in VARIANTS[p["pool"]]]
        duts = list(ex.map(lambda pv: run_dut(pv[0], pv[1], a.out), jobs))
    rows = []
    for (p, v), d in zip(jobs, duts):
        s = sail[(p["pool"], p["name"])]
        ok_runs = s["sail_status"] == "HALT" and d["dut_status"] == "HALT"
        verdict, ndiff, first = compare(words(s["sail_sig"]), words(d["dut_sig"]), p["b"]) if ok_runs else ("NOT COMPARED", "", "")
        rows.append(dict(pool=p["pool"], program=p["name"], variant=v, sail_status=s["sail_status"],
                         sail_insns=s["sail_insns"], dut_status=d["dut_status"], dut_cycles=d["dut_cycles"],
                         verdict=verdict, diff_words=ndiff, first_diff=first,
                         nonzero_words=sum(w != "00000000" for w in (words(s["sail_sig"]) or []))))
    with open(os.path.join(a.out, "aapg_vs_sail.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
    if a.control:   # negative control: Sail of program k vs DUT of program k+1, same variant
        ctl = []
        for pool in a.pools.split(","):
            pl = [p for p in progs if p["pool"] == pool]
            v = VARIANTS[pool][0]
            for k in range(len(pl) - 1):
                sa = words(sail[(pool, pl[k]["name"])]["sail_sig"])
                du = words(os.path.join(a.out, "dut", v, pl[k + 1]["name"] + ".sig"))
                ctl.append(compare(sa, du, pl[k]["b"])[0])
        print("negative control (must all be DIFF):", {x: ctl.count(x) for x in set(ctl)})
    summ = {}
    for r in rows:
        summ.setdefault((r["pool"], r["variant"]), []).append(r["verdict"])
    for (pool, v), vs in summ.items():
        print("%-7s %-24s %s" % (pool, v, {x: vs.count(x) for x in sorted(set(vs))}))
    print("sail:", {s["sail_status"]: sum(1 for t in sail.values() if t["sail_status"] == s["sail_status"]) for s in sail.values()})


if __name__ == "__main__":
    main()
