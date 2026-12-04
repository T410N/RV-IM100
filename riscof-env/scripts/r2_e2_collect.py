#!/usr/bin/env python3
"""E2: collect post-synthesis and post-route results.  Reported = route_design
for every core (decision 2026-11-12): post-route phys_opt_design -directive
Explore segfaults in Vivado 2025.2 on 10 of the 24 OOC jobs, so it is left out
for all of them; its result is kept in explore_fmax where it ran.  A core that
meets the 5 ns target is reported as ">= Fmax" (comparison cores are measured at
5 ns only, not pushed to their limit; logs/r2_e2/extra_4ns has PicoRV32 at 4 ns)
of logs/r2_e2/*.log into logs/r2_e2/e2_postroute.csv.  The post-synthesis
columns are checked against logs/r2_timing/core_synth_r2.csv (RV-IM100 cores)
and logs/extcore_summary.csv (comparison cores, R1 synthesis)."""
import csv, re, pathlib
E = pathlib.Path(__file__).resolve().parent.parent
L = E / "logs" / "r2_e2"

def parse(p):
    d = {}
    if not p.exists():
        return d
    for line in p.read_text(errors="replace").splitlines():
        m = re.match(r"E2_(SYNTH|ROUTE|FINAL) clk=\S+ period=\S+ wns=(\S+) fmax=(\S+)", line)
        if m:
            d.setdefault(f"{m[1]}_wnsv", m[2])
        if m:
            d.setdefault(f"{m[1]}_wns", m[2]); d.setdefault(f"{m[1]}_fmax", m[3])
        m = re.match(r"E2_(SYNTH|ROUTE|FINAL)_UTIL (\w+) (\S+)", line)
        if m:
            d.setdefault(f"{m[1]}_{m[2]}", m[3])
        m = re.match(r"E2_UNROUTED(_FINAL)? (\d+)", line)
        if m:
            d["unrouted" + (m[1] or "").lower()] = m[2]
        m = re.match(r"E2_OK threads=(\d+)", line)
        if m:
            d["post_threads"] = m[1]
    return d

ref = {r["variant"]: r for r in csv.DictReader(open(E / "logs/r2_timing/core_synth_r2.csv"))}
ref |= {r["core"] + "_r1": r for r in csv.DictReader(open(E / "logs/extcore_summary.csv"))}
rows = []
for log in sorted(L.glob("*.log")):
    if ".post" in log.name:
        continue
    j = log.stem
    d = parse(log) | parse(L / f"{j}.postb.log")       # FINAL = the uniform post-route step
    ex = parse(L / f"{j}.post.log")                     # full Explore form, where it did not crash
    r = {"job": j}
    for st in ("SYNTH", "ROUTE", "FINAL"):
        r[f"{st.lower()}_fmax"] = d.get(f"{st}_fmax", "")
        for k in ("LUT", "FF", "DSP", "BRAM"):
            r[f"{st.lower()}_{k.lower()}"] = d.get(f"{st}_{k}", "")
    r["unrouted"] = d.get("unrouted_final", d.get("unrouted", ""))
    r["post_threads"] = d.get("post_threads", "")
    r["explore_fmax"] = ex.get("FINAL_fmax", "crashed" if (L / f"{j}.post1.log").exists() else "")
    r["route_wns"] = d.get("ROUTE_wnsv", "")
    r["reported_fmax"] = (">=" if r["route_wns"] and float(r["route_wns"]) >= 0 else "") + r["route_fmax"]
    x = ref.get(j)
    if x and r["synth_fmax"]:
        r["synth_matches_ref"] = "yes" if abs(float(r["synth_fmax"]) - float(x["fmax_mhz"])) < 0.002 \
            and r["synth_lut"] == x["lut"] else f"NO (ref {x['fmax_mhz']} MHz, {x['lut']} LUT)"
    if r["synth_fmax"] and r["route_fmax"]:
        r["route_vs_synth_pct"] = f"{100 * (float(r['route_fmax']) / float(r['synth_fmax']) - 1):+.1f}"
    rows.append(r)
cols = list(dict.fromkeys(k for r in rows for k in r))
with open(L / "e2_postroute.csv", "w", newline="") as f:
    w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
for r in rows:
    print(f"{r['job']:24} synth {r['synth_fmax']:>8}  REPORTED {r['reported_fmax']:>10}  {r.get('route_vs_synth_pct', ''):>6}%"
          f"  explore {r['explore_fmax']:>8}  LUT {r['route_lut']:>5} FF {r['route_ff']:>5} DSP {r['route_dsp']:>2} BRAM {r['route_bram']}"
          f"  unrouted {r['unrouted']}  ref {r.get('synth_matches_ref', '-')}")
