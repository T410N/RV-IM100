#!/usr/bin/env python3
"""E3 summary: RAMB36 cells per memory and output-register setting, from r2_e3_bram.sh output.

Memory classes: data_memory, instruction_memory (fetch port), and cells with no parent module,
which in IM_7SP are the ROM copy that serves the data-load port (flattened into the load path).

    E3_OUT=logs/r2_e3_stubfree scripts/r2_e3_summary.py   -> <E3_OUT>/bram_by_memory.csv
"""
import collections, csv, glob, os, pathlib

D = pathlib.Path(__file__).resolve().parent.parent / os.environ.get("E3_OUT", "logs/r2_e3")
rows = []
for f in sorted(D.glob("*.bram.tsv")):
    k = f.name[:-len(".bram.tsv")]
    c = collections.Counter()
    for r in csv.DictReader(open(f), delimiter="\t"):
        par = r["parent"].split("/")[-1]
        cls = par if par in ("data_memory", "instruction_memory") else "rom_data_port_copy"
        c[(cls, r["doa_reg"])] += 1
    v, b = k.rsplit("_", 1)
    rows.append(dict(variant=v, benchmark=b, bram_total=sum(c.values()),
                     data_memory=c[("data_memory", "0")] + c[("data_memory", "1")],
                     fetch_rom=c[("instruction_memory", "0")] + c[("instruction_memory", "1")],
                     fetch_rom_doa_reg=",".join(sorted({d for (m, d) in c if m == "instruction_memory"})) or "-",
                     rom_data_port_copy=c[("rom_data_port_copy", "0")] + c[("rom_data_port_copy", "1")],
                     copy_doa_reg=",".join(sorted({d for (m, d) in c if m == "rom_data_port_copy"})) or "-"))
with open(D / "bram_by_memory.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)
for r in rows:
    print(" ".join(str(x) for x in r.values()))
