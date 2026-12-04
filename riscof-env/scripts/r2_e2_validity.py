#!/usr/bin/env python3
"""E2 validity table from scripts/r2_e2_validity.tcl (logs/r2_e2/validity/).

Per routed checkpoint: route completion, DRC rules by severity, the 12 check_timing
categories, setup/hold summary, clock definition, and whether the core is one of the
reported E2 rows (the 16 RV-IM100 cores and the four *_perf comparison cores; the
*_r1 rows and the 4 ns PicoRV32 runs are kept but not reported).

    scripts/r2_e2_validity.py   -> logs/r2_e2/validity/e2_validity.csv
"""
import csv, pathlib, re

D = pathlib.Path(__file__).resolve().parent.parent / "logs" / "r2_e2" / "validity"
CT = ["no_clock", "constant_clock", "pulse_width_clock", "unconstrained_internal_endpoints", "no_input_delay",
      "no_output_delay", "multiple_clock", "generated_clocks", "loops", "partial_input_delay",
      "partial_output_delay", "latch_loops"]
rows = []
for line in (D / "validity.log").read_text().splitlines():
    if not line.startswith("E2V "):
        continue
    name = line.split()[1]
    kv = dict(re.findall(r"(\w+)=(\{[^}]*\}|\S+)", line))
    r = dict(core=name, reported=not name.endswith("_r1") and not name.endswith("_4ns"),
             unrouted=int(kv["unrouted"]), clocks=kv["clocks"].strip("{}"), clk_src=kv["clk_src"], part=kv["part"],
             wns=float(kv["wns"]), tns=round(float(kv["tns"]), 3), fail_setup=int(kv["fail_setup"]),
             whs=float(kv["whs"]), ths=round(float(kv["ths"]), 3), fail_hold=int(kv["fail_hold"]))
    per = float(r["clocks"].split(":")[1])
    r["fmax_mhz"] = round(1000.0 / (per - min(r["wns"], 0.0)), 3)
    r["meets"] = r["wns"] >= 0
    rs = (D / name / "route_status.rpt").read_text()
    m = re.search(r"# of nets with routing errors\.*\s*:\s*(\d+)", rs)
    r["route_errors"] = int(m[1]) if m else None
    m = re.search(r"# of fully routed nets\.*\s*:\s*(\d+)", rs)
    r["fully_routed_nets"] = int(m[1]) if m else None
    drc = (D / name / "drc.rpt").read_text()
    sev = {}
    for rule, s, n in re.findall(r"^\|\s*(\S+)\s*\|\s*(Error|Critical Warning|Warning|Advisory)\s*\|.*\|\s*(\d+)\s*\|$", drc, re.M):
        sev.setdefault(s, []).append(f"{rule}x{n}")
    r["drc_errors"] = sum(int(x.split("x")[1]) for x in sev.get("Error", []))
    r["drc_critical"] = sum(int(x.split("x")[1]) for x in sev.get("Critical Warning", []))
    r["drc_warnings"] = " ".join(sev.get("Warning", []))
    ct = (D / name / "check_timing.rpt").read_text()
    for c in CT:
        m = re.search(rf"checking {c} \((\d+)\)", ct)
        r[f"ct_{c}"] = int(m[1]) if m else None
    rows.append(r)
with open(D / "e2_validity.csv", "w", newline="") as f:
    w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
rep = [r for r in rows if r["reported"]]
bad = [c for c in CT if c not in ("no_input_delay", "no_output_delay") and any(r[f"ct_{c}"] for r in rep)]
print(f"{len(rows)} checkpoints, {len(rep)} reported")
print("reported: unrouted", sum(r["unrouted"] for r in rep), "| route errors", sum(r["route_errors"] or 0 for r in rep),
      "| DRC errors", sum(r["drc_errors"] for r in rep), "critical", sum(r["drc_critical"] for r in rep),
      "| hold failures", sum(r["fail_hold"] for r in rep), "| check_timing issues other than I/O delay:", bad or "none")
print("clocks:", sorted({r["clocks"].split(":", 1)[1] for r in rep}), "clk_src:", sorted({r["clk_src"] for r in rep}),
      "part:", sorted({r["part"] for r in rep}))
print("I/O ports without delay (by design, out of context):",
      {r["core"]: (r["ct_no_input_delay"], r["ct_no_output_delay"]) for r in rep})
print("DRC warnings:", sorted({w.split("x")[0] for r in rep for w in r["drc_warnings"].split()}))
for r in rep:
    print(f"{r['core']:28s} WNS {r['wns']:+8.3f}  Fmax {r['fmax_mhz']:8.3f}{' (meets)' if r['meets'] else ''}")
