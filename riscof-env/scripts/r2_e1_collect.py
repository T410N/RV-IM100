#!/usr/bin/env python3
"""E1: collect the repeated clean implementations and compare them run by run.

Run 0 is the step-6 converged point (logs/sweep_exact_r2_stubfree/<build>/f<MHz>/),
runs 1..N are scripts/r2_e1_repeat.sh (logs/sweep_exact_e1_run<N>/<build>/f<MHz>/).
Per run: clk_out1 WNS (the line the sweep uses), the Design Timing Summary
(WNS, TNS, failing endpoints, WHS, THS), LUT / FF / DSP / BRAM tiles, and a SHA-256 of
the timing and utilization reports with their header lines (date, host, command)
removed, so "identical" means the full reports agree, not only the headline numbers.

    scripts/r2_e1_collect.py   -> logs/r2_e1/{e1_runs,e1_summary}.csv
"""
import csv, glob, hashlib, json, pathlib, re, statistics

ENV = pathlib.Path(__file__).resolve().parent.parent
OUT = ENV / "logs" / "r2_e1"
STATE = json.loads((ENV / "logs/sweep_exact_r2_stubfree/state.json").read_text())
HDR = re.compile(r"^\|\s*(Tool Version|Date|Host|Command|Design|Device|Design State|Speed File|Temperature Grade|Process)\b|^\s*(Tool Version|Date|Host|Command)\s*:")


def body_sha(p):
    # Vivado's header block (copyright line, then | Tool Version ... | Design State between two dash
    # rules whose length follows the -file path) is dropped up to its second rule.
    ls = open(p, errors="replace").readlines()
    rules = [i for i, l in enumerate(ls[:20]) if re.fullmatch(r"-{20,}\n?", l)]
    body = ls[rules[1] + 1:] if len(rules) >= 2 else ls
    return hashlib.sha256("".join(l for l in body if not HDR.search(l)).encode()).hexdigest()[:16]


def util(t, label):
    m = re.search(rf"^\|\s*{label}\s*\|\s*([0-9.]+)", t, re.M)
    return float(m[1]) if m else None


def one(run, key, d, log):
    t = (d / "timing.rpt").read_text(errors="replace")
    i = t.index("Design Timing Summary")
    nums = re.search(r"-{5,}.*\n\s*([-0-9.]+)\s+([-0-9.]+)\s+(\d+)\s+(\d+)\s+([-0-9.]+)\s+([-0-9.]+)\s+(\d+)", t[i:])
    u = (d / "utilization.rpt").read_text(errors="replace")
    clk = re.search(r"^CLOCK name=clk_out1\S* period=(\S+) mhz=(\S+) wns=(\S+) fmax=(\S+)", log.read_text(errors="replace"), re.M)
    return dict(build=key, run=run, clock_mhz=clk[2], period_ns=clk[1], clk_wns=clk[3], fmax=clk[4],
                wns=nums[1], tns=nums[2], tns_fail=nums[3], endpoints=nums[4], whs=nums[5], ths=nums[6], ths_fail=nums[7],
                lut=util(u, r"Slice LUTs\*?"), ff=util(u, r"Slice Registers"), dsp=util(u, "DSPs"),
                bram=util(u, "Block RAM Tile"), timing_sha=body_sha(d / "timing.rpt"), util_sha=body_sha(d / "utilization.rpt"),
                reports=str(d.relative_to(ENV)))


rows = []
for key in sorted(k for k in STATE if k.endswith("_dhrystone")):
    f = "f%g" % STATE[key]["history"][-1]["target"]
    for run, base in [(0, "sweep_exact_r2_stubfree")] + [
            (int(p.rsplit("run", 1)[1]), pathlib.Path(p).name) for p in sorted(glob.glob(str(ENV / "logs/sweep_exact_e1_run*")))]:
        d = ENV / "logs" / base / key / f
        if (d / "utilization.rpt").is_file():
            rows.append(one(run, key, d, ENV / "logs" / base / key / f"{f}.log"))
with open(OUT / "e1_runs.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)

summ = []
for key in sorted({r["build"] for r in rows}):
    rs = [r for r in rows if r["build"] == key]
    s = dict(build=key, runs=len(rs), clock_mhz=rs[0]["clock_mhz"])
    for c in ("clk_wns", "wns", "tns", "whs", "lut", "ff", "dsp", "bram"):
        v = [float(r[c]) for r in rs]
        s[c] = f"{v[0]:g}" if len(set(v)) == 1 else f"{min(v):g}..{max(v):g} (sd {statistics.pstdev(v):.3g})"
    s["reports_identical"] = len({(r["timing_sha"], r["util_sha"]) for r in rs}) == 1
    summ.append(s)
with open(OUT / "e1_summary.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, list(summ[0])); w.writeheader(); w.writerows(summ)
for s in summ:
    print(" ".join(f"{s[k]}" for k in s))
print(f"{len(rows)} runs; builds with identical reports in every run: {sum(s['reports_identical'] for s in summ)}/{len(summ)}")
