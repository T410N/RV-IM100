#!/usr/bin/env python3
"""R2: does each netlist capture execute what the RTL executes in the same window?

The R1 window map (scripts/saif_window_map.py) on the R2 builds, plus a
cross-check.  The capture timeline releases the core at 70 us and records
1200-1300 us, so the window is core cycles [(1200-70) us * f, (1300-70) us * f).
For each build the board image the sweep project loads is run on the R2 RTL
simulator (build/socs_<v>/Vsim_top) with a retire trace, and the functions
retiring in that cycle range are counted.  The netlist capture's PC samples
(saif_r2/<key>/xsim.log, mapped by scripts/r2_saif_pcmap.py into
logs/r2_saif_pcmap.csv) are then checked against them: every sampled function
must be one the RTL retires in the window, or the netlist simulation has
diverged from the RTL (and from the board).

The PC sample is the fetch PC, a few instructions ahead of retirement, so a
sample in the function the RTL enters right after the window also counts.

    scripts/r2_saif_rtlmap.py [KEY ...]   -> logs/r2_saif_rtlmap.csv
"""
import bisect, collections, csv, json, os, pathlib, subprocess, sys

ENV = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENV / "scripts"))
import r2_saif_pcmap as pm  # noqa: E402

T0_US, T1_US, START_US = 1200, 1300, 70
SLACK_US = 100   # functions the RTL runs within one window-length either side also count:
                 # the time-to-cycle map assumes release exactly at 70 us and no UART wait before 100 us
TMP = pathlib.Path(os.environ.get("PCMAP_TMP", "/tmp/rv-im100/r2_pcmap"))


def rtl_window(key, mem, mhz, elf):
    var = key.rsplit("_", 1)[0]
    addrs, names = pm.symtab(elf)
    c0, c1 = int((T0_US - START_US) * mhz), int((T1_US - START_US) * mhz)
    sl = int(SLACK_US * mhz)
    fifo = TMP / f"rtl_{key}.fifo"
    fifo.unlink(missing_ok=True); os.mkfifo(fifo)
    p = subprocess.Popen([str(ENV / f"build/socs_{var}/Vsim_top"), f"+HEX={mem}", "+NOHALT",
                          f"+TRACE={fifo}", f"+MAX_CYCLES={c1 + sl + 10}"], stdout=subprocess.DEVNULL)
    inside, after = collections.Counter(), set()
    i0 = i1 = None; n = 0
    for line in open(fifo):
        if line[0] == "S":
            continue
        a = line.split()
        cyc, pc, w = int(a[0]), int(a[1], 16), a[2]
        if w == "00000013":            # bubbles retire as pc=0 nop
            continue
        n += 1
        if cyc >= c0 and i0 is None:
            i0 = n
        k = bisect.bisect_right(addrs, pc) - 1
        f = names[k] if k >= 0 else "?"
        if c0 <= cyc < c1:
            inside[f] += 1
        elif c0 - sl <= cyc < c1 + sl:
            after.add(f)
            if cyc >= c1 and i1 is None:
                i1 = n
        elif cyc >= c1 + sl:
            break
    p.kill(); p.wait(); fifo.unlink(missing_ok=True)
    return c0, c1, i0, i1, inside, after


def main():
    state = json.load(open(ENV / f"logs/sweep_exact_{pm.TAG}/state.json"))
    saif = os.environ.get("SAIF_DIR", "saif_r2")
    pmf = ENV / "logs" / (f"r2_{saif}_pcmap.csv" if saif != "saif_r2" else "r2_saif_pcmap.csv")
    pcmap = {r["key"]: r for r in csv.DictReader(open(pmf))}
    keys = sys.argv[1:] or sorted(pcmap)
    rows = []
    for key in keys:
        var, bench = key.rsplit("_", 1)
        mhz = state[key]["history"][-1]["clk"]
        img = pm.image_of(key)
        elf, mem = pm.build_elf(var, bench, mhz)
        c0, c1, i0, i1, inside, after = rtl_window(key, img, mhz, elf)
        tot = sum(inside.values()) or 1
        rtl_top = "; ".join(f"{k} {100 * v / tot:.0f}%" for k, v in inside.most_common(5))
        gls = pcmap.get(key, {})
        gls_fns = {x.rsplit(" ", 1)[0] for x in gls.get("functions", "").split("; ") if x}
        allowed = set(inside) | after
        if not gls_fns:
            verdict = "no netlist PC samples"
        elif gls.get("verdict", "").startswith("SUSPECT"):
            verdict = "DIVERGED (" + gls["verdict"][9:] + ")"
        # a sample "f|g" (PC bits missing from the netlist bus) counts if any alternative is allowed
        elif all(set(x.split("|")) & allowed for x in gls_fns):
            verdict = "MATCH"
        else:
            verdict = "DIVERGED (netlist in " + ", ".join(sorted(x for x in gls_fns if not set(x.split("|")) & allowed)) + ")"
        rows.append(dict(key=key, clock_mhz=f"{mhz:.6f}", window_cycles=f"{c0}-{c1}",
                         window_instret=f"{i0}-{i1}", rtl_functions=rtl_top,
                         netlist_functions=gls.get("functions", ""), verdict=verdict))
        print(f"{key:<32} {verdict:<40} RTL: {rtl_top} | netlist: {gls.get('functions', '')}", flush=True)
    out = ENV / "logs" / (f"r2_{saif}_rtlmap.csv" if saif != "saif_r2" else "r2_saif_rtlmap.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("wrote", out)


if __name__ == "__main__":
    main()
