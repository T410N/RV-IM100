#!/usr/bin/env python3
"""R2 power table from the v3 captures (zero-delay, PC-checked against the RTL), and E4.

Per build (saif_r3/<key>, 32; saif_e4/<variant>_<mode>stub_dhrystone, 4):
  * every category of power_saif.rpt and the read_saif coverage
  * core-attributable dynamic = dynamic - PLL - I/O            (the R1 T4 definition)
  * CPU-instance dynamic (hierarchy row rv*), its instruction and data memories,
    and the BRAM tile count of the SoC
  * the RTL cross-check verdict (logs/r2_saif_r3_rtlmap.csv)
Performance at the R2 clock (logs/sweep_exact_r2/state.json) and the R2 cycles per
iteration (logs/r2_iter/per_iteration_r2.csv):
  CoreMark it/s, CM/W, mJ per CoreMark iteration; Dhrystones/s, uJ per Dhrystone;
  each also per core-attributable watt.  R1 (revision_0922/T4) beside it.
E4 (reviewer R1-2a): each optimisation step re-compared at an equal BRAM count, with the
stub-patched copies standing in for one side (cycles and clock unchanged, see
revision_r2/E3_E5_findings.md).

    scripts/r2_power_collect.py   -> logs/r2_power/{r2_saif_power,r2_energy,e4_equal_bram}.csv

SWEEP_TAG=r2_stubfree SAIF_DIR=saif_stubfree: the stub-free builds (.sweep/r2_stubfree,
logs/sweep_exact_r2_stubfree, logs/r2_saif_stubfree_rtlmap.csv) -> logs/r2_power_r2_stubfree/.
There the stub-patched E4 copies do not apply: the "as built" rows of e4_equal_bram.csv
are already at equal BRAM.
"""
import csv, json, os, pathlib, re

ENV = pathlib.Path(__file__).resolve().parent.parent
ROOT = ENV.parent
TAG = os.environ.get("SWEEP_TAG", "r2")
SAIF = os.environ.get("SAIF_DIR", "saif_r3")
OUT = ENV / "logs" / ("r2_power" if TAG == "r2" else f"r2_power_{TAG}"); OUT.mkdir(parents=True, exist_ok=True)


def cat(t, label):
    m = re.search(rf"^\|\s*{re.escape(label)}\s*\|\s*([<0-9.]+)", t, re.M)
    return 0.0 if not m or m.group(1).startswith("<") else float(m.group(1))


def hier(t):
    rows = []
    t = t[t.rfind("3.1 By Hierarchy"):]   # the last one: the first is the table of contents
    for m in re.finditer(r"^\|(\s*)(\S+)\s*\|\s*([<0-9.]+)\s*\|(.*)$", t, re.M):
        cells = [c.strip() for c in m.group(4).split("|")]
        v = 0.0 if m.group(3).startswith("<") else float(m.group(3))
        rows.append(((len(m.group(1)) - 1) // 2, m.group(2), v, cells))
    return rows


def one(d, proj):
    t = (d / "power_saif.rpt").read_text()
    r = dict(total=cat(t, "Total On-Chip Power (W)"), dynamic=cat(t, "Dynamic (W)"),
             static=cat(t, "Device Static (W)"), clocks=cat(t, "Clocks"), signals=cat(t, "Signals"),
             logic=cat(t, "Slice Logic"), bram=cat(t, "Block RAM"), dsp=cat(t, "DSPs"),
             pll=cat(t, "PLL"), io=cat(t, "I/O"))
    r["core_attr"] = round(r["dynamic"] - r["pll"] - r["io"], 4)
    h = hier((d / "power_saif_hier.rpt").read_text())
    # BRAM tiles from the routed utilization report.  (The power hierarchy's "Bram #" column
    # is not the tile count: it reads 20 on RV64IM_5SP, which has no block RAM.)
    u = next(proj.glob("*.runs/impl_1/*_utilization_placed.rpt"))
    r["bram_tiles"] = float(re.search(r"^\| Block RAM Tile\s*\|\s*([0-9.]+)", u.read_text(), re.M).group(1))
    core = next(x for x in h if x[0] == 1 and re.match(r"rv\d+i", x[1]))
    r["core_inst"] = core[2]
    i = h.index(core)
    sub = [x for x in h[i + 1:]]
    sub = sub[:next((j for j, x in enumerate(sub) if x[0] <= 1), len(sub))]
    r["imem"] = sum(x[2] for x in sub if x[0] == 2 and x[1] == "instruction_memory")
    r["dmem"] = sum(x[2] for x in sub if x[0] == 2 and x[1] == "data_memory")
    r["core_excl_mem"] = round(r["core_inst"] - r["imem"] - r["dmem"], 4)
    m = re.search(r"Design nets matched = (\d+) of (\d+)", (d / "power.log").read_text())
    r["coverage_pct"] = round(100 * int(m.group(1)) / int(m.group(2)), 1)
    return r


def main():
    state = json.load(open(ENV / f"logs/sweep_exact_{TAG}/state.json"))
    cyc = {r["variant"]: r for r in csv.DictReader(open(ENV / "logs/r2_iter/per_iteration_r2.csv"))}
    rtl = {r["key"]: r["verdict"] for r in csv.DictReader(open(ENV / f"logs/r2_{SAIF}_rtlmap.csv"))}
    r1 = {(r["variant"], r["bench"]): r for r in csv.DictReader(open(ROOT / "revision_0922/T4/T4_saif_authoritative.csv"))}

    def perf(var, bench, mhz):
        c = float(cyc[var]["cm_cyc_per_iter" if bench == "coremark" else "dh_cyc_per_iter"])
        return mhz * 1e6 / c

    rows = []
    for key in sorted(state):
        var, bench = key.rsplit("_", 1)
        d = ENV / SAIF / key
        if not (d / "power_saif.rpt").is_file():
            continue
        mhz = state[key]["history"][-1]["clk"]
        r = dict(key=key, variant=var, bench=bench, set="R2", stub="", clock_mhz=mhz, **one(d, ROOT / "RV-IM100_RTL/project_files/.sweep" / TAG / key),
                 rtl_check=rtl.get(key, "not checked"))
        r["iter_per_s"] = perf(var, bench, mhz)
        o = r1.get((var, bench), {})
        r["r1_total"] = o.get("saif_total", ""); r["r1_core_attr"] = o.get("core_attributable_dyn", "")
        rows.append(r)
    for d in sorted((ENV / "saif_e4").glob("*_*stub_dhrystone")) if TAG == "r2" else []:
        if not (d / "power_saif.rpt").is_file():
            continue
        tag = d.name[:-len("_dhrystone")]
        var, mode = tag.rsplit("_", 1)
        key = f"{var}_dhrystone"
        mhz = state[key]["history"][-1]["clk"]
        r = dict(key=f"{tag}_dhrystone", variant=var, bench="dhrystone", set="E4", stub=mode, clock_mhz=mhz,
                 **one(d, ROOT / "RV-IM100_RTL/project_files/.sweep/e4" / f"{key}_{mode}"), rtl_check="same image and clock as " + key, iter_per_s=perf(var, "dhrystone", mhz),
                 r1_total="", r1_core_attr="")
        rows.append(r)
    for r in rows:
        r["uJ_or_mJ_per_iter_total"] = round((1e6 if r["bench"] == "dhrystone" else 1e3) * r["total"] / r["iter_per_s"], 5)
        r["uJ_or_mJ_per_iter_core_attr"] = round((1e6 if r["bench"] == "dhrystone" else 1e3) * r["core_attr"] / r["iter_per_s"], 5)
        r["uJ_or_mJ_per_iter_core_inst"] = round((1e6 if r["bench"] == "dhrystone" else 1e3) * r["core_inst"] / r["iter_per_s"], 5)
        r["iter_per_s"] = round(r["iter_per_s"], 3)
    f = list(rows[0])
    with open(OUT / "r2_saif_power.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=f); w.writeheader(); w.writerows(rows)

    # energy per variant (units: CoreMark mJ/iteration, Dhrystone uJ/iteration)
    by = {(r["variant"], r["bench"], r["stub"]): r for r in rows}
    en = []
    for var in sorted({r["variant"] for r in rows if r["set"] == "R2"}):
        cm, dh = by.get((var, "coremark", "")), by.get((var, "dhrystone", ""))
        e = dict(variant=var)
        if cm:
            e.update(cm_clock=cm["clock_mhz"], coremark_its=cm["iter_per_s"], cm_total_W=cm["total"],
                     CM_per_W=round(cm["iter_per_s"] / cm["total"], 2),
                     cm_core_attr_W=cm["core_attr"], mJ_per_CM_core_attr=cm["uJ_or_mJ_per_iter_core_attr"],
                     cm_bram=cm["bram_tiles"], cm_rtl=cm["rtl_check"],
                     r1_cm_total_W=cm["r1_total"], r1_cm_core_attr_W=cm["r1_core_attr"])
        if dh:
            e.update(dh_clock=dh["clock_mhz"], dhrystones_per_s=dh["iter_per_s"], dh_total_W=dh["total"],
                     dh_core_attr_W=dh["core_attr"], uJ_per_Dhry_total=dh["uJ_or_mJ_per_iter_total"],
                     uJ_per_Dhry_core_attr=dh["uJ_or_mJ_per_iter_core_attr"], dh_bram=dh["bram_tiles"],
                     dh_rtl=dh["rtl_check"], r1_dh_total_W=dh["r1_total"], r1_dh_core_attr_W=dh["r1_core_attr"])
        en.append(e)
    keys = []
    for e in en:
        keys += [k for k in e if k not in keys]
    with open(OUT / "r2_energy.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(en)

    # E4: each step at an equal BRAM count (Dhrystone)
    def dh(var, stub=""):
        return by.get((var, "dhrystone", stub))
    steps = [
        ("RV64 7SP_BRAM -> 7SP_BRAM_Opt (R1-2a)", ("RV64IM_7SP_BRAM", ""), ("RV64IM_7SP_BRAM_Opt", ""),
         [(("RV64IM_7SP_BRAM", "removestub"), ("RV64IM_7SP_BRAM_Opt", "")),
          (("RV64IM_7SP_BRAM", ""), ("RV64IM_7SP_BRAM_Opt", "addstub"))]),
        ("RV64 8SP_withoutOpt -> 8SP", ("RV64IM_8SP_withoutOpt", ""), ("RV64IM_8SP", ""),
         [(("RV64IM_8SP_withoutOpt", "removestub"), ("RV64IM_8SP", ""))]),
        ("RV32 7SP_BRAM_Opt -> 8SP", ("RV32IM_7SP_BRAM_Opt", ""), ("RV32IM_8SP", ""),
         [(("RV32IM_7SP_BRAM_Opt", ""), ("RV32IM_8SP", "removestub"))]),
    ]
    e4 = []
    for name, a, b, eq in steps:
        for label, (x, y) in [("as built", (a, b))] + [(f"equal BRAM ({dh(*p[0])['bram_tiles']})", p) for p in eq
                                                        if dh(*p[0]) and dh(*p[1])]:   # stub-patched E4 copies exist only for r2
            ra, rb = dh(*x), dh(*y)
            if not ra or not rb:
                continue
            row = dict(step=name, comparison=label,
                       from_build=f"{x[0]}{'_' + x[1] if x[1] else ''}", from_bram=ra["bram_tiles"],
                       to_build=f"{y[0]}{'_' + y[1] if y[1] else ''}", to_bram=rb["bram_tiles"])
            for m, col in (("total", "uJ_or_mJ_per_iter_total"), ("core_attr", "uJ_or_mJ_per_iter_core_attr"),
                           ("core_inst", "uJ_or_mJ_per_iter_core_inst")):
                row[f"from_uJ_{m}"] = ra[col]; row[f"to_uJ_{m}"] = rb[col]
                row[f"change_pct_{m}"] = round(100 * (rb[col] - ra[col]) / ra[col], 1)
            e4.append(row)
    with open(OUT / "e4_equal_bram.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(e4[0])); w.writeheader(); w.writerows(e4)

    print(f"{len(rows)} builds -> {OUT}/r2_saif_power.csv, r2_energy.csv, e4_equal_bram.csv")
    for r in rows:
        print(f"{r['key']:42s} {r['clock_mhz']:8.3f} BRAM {r['bram_tiles']:4g} total {r['total']:.3f} "
              f"core-attr {r['core_attr']:.3f} (R1 {r['r1_core_attr'] or '-':>5}) inst {r['core_inst']:.3f} "
              f"cov {r['coverage_pct']}%  {r['rtl_check'][:20]}")
    print()
    for r in e4:
        print(f"{r['step']:40s} {r['comparison']:16s} {r['from_build']:30s}({r['from_bram']}) -> {r['to_build']:30s}({r['to_bram']}) "
              f"total {r['change_pct_total']:+6.1f}%  core-attr {r['change_pct_core_attr']:+6.1f}%  core-inst {r['change_pct_core_inst']:+6.1f}%")


if __name__ == "__main__":
    main()
