#!/usr/bin/env python3
"""Cycle-exact equivalence of two simulator builds on every reported workload.

Runs each workload on an old build (default: build_r1_frozen, the simulators
behind the R1 numbers) and a new build (default: build, after an RTL fix) and
compares:

  * the retire trace -- one line per committed instruction with its cycle
    stamp, PC, instruction word and destination value -- streamed through a
    FIFO into SHA-256, so a multi-GB trace is never written to disk;
  * the profile counters (cycles, retired, branch/jump/load/store/mul/div and
    every stall-cycle counter of the CPI stack);
  * the UART byte stream (the benchmark's own output and Embench's
    mcycle/minstret report).

Identical traces mean identical cycle counts, CPI and results; the profile
and UART comparisons are reported separately so a difference can be located.

Workloads (per variant, from the same images the R1 numbers came from):
  board    Dhrystone and CoreMark ROM images of the variant's own Vivado
           project, first --instr retired instructions (the CPI-stack basis)
  embench  all 19 Embench-IoT builds of the variant's ISA, run to completion
  micro    every micro-kernel image of the variant's ISA, run to completion

Usage:
    scripts/equiv_check.py [--workloads board embench micro] [--jobs 8] [variant ...]
"""
import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ENV, "scripts"))
os.environ.setdefault("RVIM_SOURCE", "socs")
import profile_all as P  # noqa: E402  (find_image, project_dir)
from variants import all_variants  # noqa: E402


def read_prof_text(text):
    d = {}
    for line in text.splitlines():
        f = line.split()
        if len(f) == 2:
            d[f[0]] = int(f[1])
        elif len(f) == 4:
            d[f[0]] = int(f[1]); d[f[2]] = int(f[3])
    return d


def workloads(v, kinds, instr):
    isa = "rv%d%s" % (v["xlen"], v["ext"].lower())
    out = []
    if "board" in kinds:
        for b in ("dhrystone", "coremark"):
            img = P.find_image(v, b)
            if img:
                out.append(("board", b, img,
                            ["+NOHALT", "+MAX_INSTR=%d" % instr, "+MAX_CYCLES=400000000"]))
    if "embench" in kinds:
        d = os.path.join(ENV, "build", "embench", isa)
        for f in sorted(os.listdir(d)):
            if f.endswith(".hex"):
                out.append(("embench", f[:-4], os.path.join(d, f),
                            ["+HALT_ADDR=10012000", "+MAX_CYCLES=400000000"]))
    if "micro" in kinds:
        imgs = json.load(open(os.path.join(ENV, "microkernels/out/images.json")))
        for k in imgs:
            if k["xlen"] == v["xlen"] and k["ext"] == v["ext"]:
                out.append(("micro", k["name"], k["image"], ["+MAX_CYCLES=50000000"]))
    return out


def run_one(exe, img, extra, tmp):
    """Run one simulation; return (trace sha256, n trace lines, prof text, uart bytes, stdout)."""
    fifo = os.path.join(tmp, "trace.fifo")
    os.mkfifo(fifo)
    prof, uart = os.path.join(tmp, "p.txt"), os.path.join(tmp, "u.txt")
    h, n = hashlib.sha256(), [0]

    def drain():
        with open(fifo, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
                n[0] += chunk.count(b"\n")

    t = threading.Thread(target=drain)
    t.start()
    try:
        r = subprocess.run([exe, "+HEX=" + img, "+TRACE=" + fifo, "+PROF=" + prof,
                            "+UART=" + uart] + extra, capture_output=True, text=True,
                           timeout=6 * 3600)
    finally:
        # unblock the reader if the simulator never opened the FIFO
        if t.is_alive():
            try:
                os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
            except OSError:
                pass
        t.join()
    rd = lambda p, m: open(p, m).read() if os.path.exists(p) else None  # noqa: E731
    return h.hexdigest(), n[0], rd(prof, "r"), rd(uart, "rb"), r.stdout.strip()


def compare(job):
    v, (kind, name, img, extra), old_root, new_root = job
    res = {}
    for side, root in (("old", old_root), ("new", new_root)):
        exe = os.path.join(root, v["name"], "Vsim_top")
        with tempfile.TemporaryDirectory() as tmp:
            res[side] = run_one(exe, img, extra, tmp)
    o, n = res["old"], res["new"]
    prof = read_prof_text(o[2]) if o[2] else {}
    row = dict(variant=v["name"], kind=kind, workload=name,
               trace_lines=o[1], cycles=prof.get("cycles", ""), retired=prof.get("retired", ""),
               trace_same=o[0] == n[0] and o[1] == n[1],
               prof_same=o[2] == n[2] and o[2] is not None,
               uart_same=o[3] == n[3],
               end_same=o[4].split(" code=")[0].split()[:2] == n[4].split(" code=")[0].split()[:2]
               if o[4] and n[4] else o[4] == n[4],
               old_end=o[4], new_end=n[4])
    if not row["prof_same"] and o[2] and n[2]:
        po, pn = read_prof_text(o[2]), read_prof_text(n[2])
        row["prof_diff"] = "; ".join("%s %s->%s" % (k, po.get(k), pn.get(k))
                                     for k in sorted(set(po) | set(pn)) if po.get(k) != pn.get(k))
    row["identical"] = row["trace_same"] and row["prof_same"] and row["uart_same"]
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variants", nargs="*")
    ap.add_argument("--old-root", default=os.path.join(ENV, "build_r1_frozen"))
    ap.add_argument("--new-root", default=os.path.join(ENV, "build"))
    ap.add_argument("--workloads", nargs="*", default=["board", "embench", "micro"])
    ap.add_argument("--instr", type=int, default=10_000_000)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--csv", required=True)
    args = ap.parse_args()

    vs = [v for v in all_variants()
          if not args.variants or v["name"] in args.variants
          or v["name"].replace("socs_", "") in args.variants]
    jobs = [(v, w, args.old_root, args.new_root)
            for v in vs for w in workloads(v, args.workloads, args.instr)]
    print("%d comparisons over %d variants" % (len(jobs), len(vs)), flush=True)
    rows = []
    with cf.ThreadPoolExecutor(args.jobs) as ex:
        for r in ex.map(compare, jobs):
            rows.append(r)
            if not r["identical"]:
                print("DIFF %-28s %-8s %-28s trace=%s prof=%s uart=%s %s"
                      % (r["variant"], r["kind"], r["workload"], r["trace_same"],
                         r["prof_same"], r["uart_same"], r.get("prof_diff", "")), flush=True)
    keys = ["variant", "kind", "workload", "identical", "trace_same", "prof_same", "uart_same",
            "end_same", "trace_lines", "cycles", "retired", "old_end", "new_end", "prof_diff"]
    os.makedirs(os.path.dirname(os.path.abspath(args.csv)), exist_ok=True)
    with open(args.csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    same = sum(r["identical"] for r in rows)
    print("\n%d/%d workloads cycle-exact identical (trace, profile and UART); csv: %s"
          % (same, len(rows), args.csv))
    for v in vs:
        sel = [r for r in rows if r["variant"] == v["name"]]
        print("  %-28s %3d/%-3d" % (v["name"], sum(r["identical"] for r in sel), len(sel)))
    sys.exit(0 if same == len(rows) else 1)


if __name__ == "__main__":
    main()
