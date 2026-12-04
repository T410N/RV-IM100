#!/usr/bin/env python3
"""MANIFEST.csv of the board bitstreams written by r2_bitstreams.sh (R1 format plus image columns).

For each build: the converged point from logs/sweep_exact_<tag>/state.json, checked
against the routed run the bitstream came from (BIT_OK period/WNS in
logs/sweep_exact_<tag>/bit/<build>.log), the image the routed copy's
Instruction_Memory.v reads ($readmemh, with its SHA-256 and word count) and the
copy's UART_TX BAUD_DIV.  Fails on any mismatch.

    SWEEP_TAG=r2_stubfree scripts/r2_bit_manifest.py
"""
import csv, hashlib, json, os, pathlib, re, sys

ENV = pathlib.Path(__file__).resolve().parent.parent
ROOT = ENV.parent
TAG = os.environ.get("SWEEP_TAG", "r2")
STATE = json.loads((ENV / "logs" / f"sweep_exact_{TAG}" / "state.json").read_text())
BITLOG = ENV / "logs" / f"sweep_exact_{TAG}" / "bit"
OUT = ROOT / "bitstream" / TAG
SKIP = re.compile(r"\.cache/|\.runs/|\.gen/|\.ip_user_files/|\.sim/|\.hw/")
T2 = {f"{r['variant']}_{r['benchmark']}": float(r["clock_mhz"])
      for r in csv.DictReader(open(ROOT / "evidence" / "CONFIGURATIONS_perbench.csv"))}


def srcs(work, name):
    return [p for p in work.rglob(name) if not SKIP.search(str(p))]


rows, bad = [], []
for k in sorted(STATE):
    st = STATE[k]
    h = st["history"][-1]
    assert st["done"] and h["ok"], k
    var, b = k.rsplit("_", 1)
    mhz = f"{h['clk']:.3f}".rstrip("0").rstrip(".")
    bit = OUT / f"{var}_{b}_{mhz}MHz.bit"
    m = re.search(r"BIT_OK period=(\S+) wns=(\S+)", (BITLOG / f"{k}.log").read_text())
    if not bit.is_file() or not m:
        bad.append(f"{k}: no bitstream / BIT_OK"); continue
    period, wns = float(m[1]), float(m[2])
    # Vivado prints the period rounded to 1 ps
    if abs(period - 1000.0 / h["clk"]) > 5e-4 or abs(wns - h["wns"]) > 5e-4:
        bad.append(f"{k}: routed {1000/period:.6f} MHz WNS {wns:+.3f} != state {h['clk']:.6f} {h['wns']:+.3f}")
    work = ROOT / "RV-IM100_RTL" / "project_files" / ".sweep" / TAG / k
    imgs = {n for f in srcs(work, "Instruction_Memory.v")
            for n in re.findall(r'\$readmemh\("\./([^"]+)"', f.read_text(errors="replace"))}
    if len(imgs) != 1:
        bad.append(f"{k}: images {imgs}"); continue
    img = imgs.pop()
    # build_image_exact.sh names the image <bench>_<ISA>_<exact MHz, 6 decimals, trailing zeros cut>MHz.mem
    exp_img = f"{b}_{var.split('_')[0]}_{h['clk']:.6f}".rstrip("0").rstrip(".") + "MHz.mem"
    if img != exp_img:
        bad.append(f"{k}: image {img}, expected {exp_img}")
    path = next(p for p in srcs(work, img))
    data = path.read_bytes()
    baud = {int(x) for f in srcs(work, "UART_TX.v")
            for x in re.findall(r"BAUD_DIV\s*=\s*(\d+)", f.read_text(errors="replace"))}
    exp_baud = round(h["clk"] * 1e6 / 115200)
    if baud != {exp_baud}:
        bad.append(f"{k}: BAUD_DIV {baud}, expected {exp_baud}")
    rows.append(dict(bitstream=bit.name, variant=var, benchmark=b, clock_mhz=f"{h['clk']:.3f}",
                     wns_ns=f"{h['wns']:+.3f}", fmax_mhz=f"{h['fmax']:.3f}",
                     headroom_pct=f"{(h['fmax'] - h['clk']) / h['clk'] * 100:+.2f}", baud_div=exp_baud,
                     size_bytes=bit.stat().st_size, r1_clock_mhz=f"{T2[k]:.3f}", image=img,
                     image_words=len(data.split()), image_sha256=hashlib.sha256(data).hexdigest(),
                     bit_sha256=hashlib.sha256(bit.read_bytes()).hexdigest()))
if bad:
    sys.exit("MISMATCH\n" + "\n".join(bad))
with open(OUT / "MANIFEST.csv", "w", newline="") as f:
    w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
print(f"{len(rows)} bitstreams, all checks passed -> {OUT / 'MANIFEST.csv'}")
