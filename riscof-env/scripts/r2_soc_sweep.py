#!/usr/bin/env python3
"""R2 SoC PLL sweep of the 32 board builds (Dhrystone and CoreMark of 16 variants).

The R1 rule (scripts/sweep_freq.py) on the R2 RTL: a build is done when it
meets timing (WNS >= 0) and closes within 1 MHz of the clock it runs at, or
when a tighter clock has already failed.  Otherwise the next target is
floor(Fmax), one MHz away if that repeats the target.  Every point goes
through scripts/sweep_exact.sh with SWEEP_TAG=r2: a fresh copy of the project
under RV-IM100_RTL/project_files/.sweep/r2/, the PLL's exact output frequency, an image compiled
for it and the matching UART divisor.  The R1 projects are never touched.

Start point: the R1 run clock (bitstream/MANIFEST.csv).
State: logs/sweep_exact_r2/state.json (resumable; done builds are skipped).
SWEEP_TAG=<tag> (default r2) sweeps into .sweep/<tag>/ and logs/sweep_exact_<tag>/.
Any tag other than r2 starts from the paper's R1 run clocks (Table II,
evidence/CONFIGURATIONS_perbench.csv): bitstream/MANIFEST.csv (09-10), which
the r2 sweep started from, is stale for 5 builds.

    scripts/r2_soc_sweep.py [--workers 4] [--only VARIANT_BENCH ...]
"""
import argparse, csv, json, math, pathlib, re, subprocess, threading, time
from concurrent.futures import ThreadPoolExecutor

ENV = pathlib.Path(__file__).resolve().parent.parent
ROOT = ENV.parent
TAG = __import__("os").environ.get("SWEEP_TAG", "r2")
OUT = ENV / "logs" / f"sweep_exact_{TAG}"; OUT.mkdir(parents=True, exist_ok=True)
START = ROOT / "bitstream" / "MANIFEST.csv" if TAG == "r2" else ROOT / "evidence" / "CONFIGURATIONS_perbench.csv"
STATE = OUT / "state.json"
MAX_ITERS = 6
ROW = re.compile(r"^\s*(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(meets|FAILS|FAILED)\s*$", re.M)
lock = threading.Lock()


def save(state):
    with lock:
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1))
        tmp.replace(STATE)


def point(v, b, f):
    """One implementation at requested frequency f -> dict or None."""
    r = subprocess.run(["bash", str(ENV / "scripts" / "sweep_exact.sh"), v, b, f"{f:g}"],
                       env={**__import__("os").environ, "SWEEP_TAG": TAG},
                       capture_output=True, text=True)
    (OUT / f"{v}_{b}" / "driver.log").open("a").write(r.stdout + r.stderr)
    m = ROW.search(r.stdout)
    if not m or m.group(6) == "FAILED":
        return None
    asked, exact, wns, lut, fmax, verdict = m.groups()
    return dict(target=f, clk=float(exact), wns=float(wns), lut=int(lut) if lut.isdigit() else None,
                fmax=float(fmax), head=round(float(fmax) - float(exact), 3))


def run(job, state):
    key = f"{job['variant']}_{job['benchmark']}"
    st = state[key]
    if st["done"]:
        return
    tried = {h["target"] for h in st["history"]}
    target = st["next"]
    for _ in range(MAX_ITERS - len(st["history"])):
        if target in tried:
            st["note"] = "oscillation"; break
        tried.add(target)
        t0 = time.time()
        h = point(job["variant"], job["benchmark"], target)
        if h is None:
            st["note"] = f"implementation failed at {target}"; break
        worse = any(x["wns"] < 0 and x["clk"] > h["clk"] for x in st["history"])
        h["ok"] = h["wns"] >= 0 and (h["head"] <= 1.0 or worse)
        h["secs"] = round(time.time() - t0)
        st["history"].append(h)
        print(f"{key:<34} {target:>8g} -> {h['clk']:9.3f}  WNS {h['wns']:+.3f}  Fmax {h['fmax']:8.3f}"
              f"  head {h['head']:+.2f}  {'CONVERGED' if h['ok'] else ''} ({h['secs']}s)", flush=True)
        if h["ok"]:
            st["done"] = True; save(state); break
        nxt = int(math.floor(h["fmax"]))
        if nxt == target:
            nxt = target - 1 if h["wns"] < 0 else target + 1
        target = st["next"] = nxt
        save(state)
    save(state)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    jobs = [r for r in csv.DictReader(open(START))]
    state = json.loads(STATE.read_text()) if STATE.is_file() else {}
    for j in jobs:
        k = f"{j['variant']}_{j['benchmark']}"
        state.setdefault(k, {"r1_clock": float(j["clock_mhz"]), "next": float(j["clock_mhz"]),
                             "history": [], "done": False})
    save(state)
    if a.only:
        jobs = [j for j in jobs if f"{j['variant']}_{j['benchmark']}" in a.only]
    # largest designs first, so the long RV64 builds do not trail at the end
    jobs.sort(key=lambda j: (not j["variant"].startswith("RV64"), j["variant"]))
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda j: run(j, state), jobs))
    print("\n=== finished ===")
    for k in sorted(state):
        s = state[k]; h = s["history"][-1] if s["history"] else None
        best = max((x for x in s["history"] if x["wns"] >= 0), key=lambda x: x["clk"], default=None)
        print(f"{k:<34} R1 {s['r1_clock']:8.3f}  {'done' if s['done'] else 'OPEN ' + s.get('note', '')}"
              + (f"  clock {best['clk']:8.3f}  WNS {best['wns']:+.3f}  LUT {best['lut']}" if best else ""))


if __name__ == "__main__":
    main()
