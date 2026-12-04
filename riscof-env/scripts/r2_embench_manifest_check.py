#!/usr/bin/env python3
"""Check the Embench FPGA builds of r2_embench_fpga.sh / r2_embench_retry.sh and add hashes.

For every row of bitstream/<tag>/embench/MANIFEST.csv: the bitstream exists; the
routed log's clk_out1 clock equals build_clock_mhz and its WNS equals wns_ns (>= 0);
the copy RV-IM100_RTL/project_files/.sweep/<tag>/<v>_embench_<b> reads exactly one image, <b>.mem,
byte-identical to build/embench_fpga/<isa>/<b>.mem; its Instruction_Memory.v has
no trap stub; its BAUD_DIV is round(build clock / 115200).  Adds image_sha256 and
bit_sha256 columns.  Fails on any mismatch.

    SWEEP_TAG=r2_stubfree scripts/r2_embench_manifest_check.py
"""
import csv, hashlib, os, pathlib, re, sys

ENV = pathlib.Path(__file__).resolve().parent.parent
ROOT = ENV.parent
TAG = os.environ.get("SWEEP_TAG", "r2")
EMB = ROOT / "bitstream" / TAG / "embench"
LOGS = ENV / "logs" / f"{TAG}_embench_fpga"
SKIP = re.compile(r"\.cache/|\.runs/|\.gen/|\.ip_user_files/|\.sim/|\.hw/")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def srcs(work, name):
    return [p for p in work.rglob(name) if not SKIP.search(str(p))]


rows = list(csv.DictReader(open(EMB / "MANIFEST.csv")))
bad = []
for r in rows:
    v, b, isa = r["variant"], r["benchmark"], r["isa"]
    k = f"{v}_{b}"
    bit = EMB / r["path"]
    if not bit.is_file():
        bad.append(f"{k}: no bitstream"); continue
    m = re.search(r"^CLOCK name=clk_out1\S* mhz=(\S+) wns=(\S+)",   # mhz = 1000 / period rounded to 1 ps
                  (LOGS / f"{k}.log").read_text(errors="replace"), re.M)
    clk = float(r["build_clock_mhz"])
    if not m or abs(1000.0 / float(m[1]) - 1000.0 / clk) > 6e-4 or float(m[2]) != float(r["wns_ns"]) or float(m[2]) < 0:
        bad.append(f"{k}: routed {m and m.groups()} vs manifest {clk} {r['wns_ns']}")
    work = ROOT / "RV-IM100_RTL" / "project_files" / ".sweep" / TAG / f"{v}_embench_{b}"
    ims = srcs(work, "Instruction_Memory.v")
    names = {n for f in ims for n in re.findall(r'\$readmemh\("\./([^"]+)"', f.read_text(errors="replace"))}
    if names != {f"{b}.mem"}:
        bad.append(f"{k}: images {names}")
    if any(re.search(r"^\s*data\[70\d\d\]", f.read_text(errors="replace"), re.M) for f in ims):
        bad.append(f"{k}: trap stub present")
    ref = ENV / "build" / "embench_fpga" / isa / f"{b}.mem"
    img = [p for p in srcs(work, f"{b}.mem")]
    if len(img) != 1 or sha(img[0]) != sha(ref):
        bad.append(f"{k}: image differs from {ref}")
    baud = {int(x) for f in srcs(work, "UART_TX.v")
            for x in re.findall(r"BAUD_DIV\s*=\s*(\d+)", f.read_text(errors="replace"))}
    if baud != {round(clk * 1e6 / 115200)}:
        bad.append(f"{k}: BAUD_DIV {baud} for {clk} MHz")
    r["image_sha256"] = sha(ref)
    r["bit_sha256"] = sha(bit)
if bad:
    sys.exit("MISMATCH\n" + "\n".join(bad))
with open(EMB / "MANIFEST.csv", "w", newline="") as f:
    w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
print(f"{len(rows)} Embench bitstreams, all checks passed; hashes added to {EMB / 'MANIFEST.csv'}")
