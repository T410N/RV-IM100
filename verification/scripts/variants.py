#!/usr/bin/env python3
"""Discover all 16 RV-IM100 variants under ../rtl/ and describe each one."""
import os
import re

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RTL = os.path.join(REPO, "rtl")

ORDER = [
    ("RV32s", "RV32I_5SP"),
    ("RV32s", "RV32IM_5SP"),
    ("RV32s", "RV32IM_6SP"),
    ("RV32s", "RV32IM_7SP"),
    ("RV32s", "RV32IM_7SP_BRAM"),
    ("RV32s", "RV32IM_7SP_BRAM_Opt"),
    ("RV32s", "RV32IM_8SP"),
    ("RV32s", "RV32IM_8SP_withoutOpt"),
    ("RV64s", "RV64I_5SP"),
    ("RV64s", "RV64IM_5SP"),
    ("RV64s", "RV64IM_6SP"),
    ("RV64s", "RV64IM_7SP"),
    ("RV64s", "RV64IM_7SP_BRAM"),
    ("RV64s", "RV64IM_7SP_BRAM_Opt"),
    ("RV64s", "RV64IM_8SP"),
    ("RV64s", "RV64IM_8SP_withoutOpt"),
]


def core_file(vdir):
    """Find the core top module (carries MMIO taps, not the SoC wrapper)."""
    hits = []
    for f in sorted(os.listdir(vdir)):
        if not f.endswith(".v") or f.endswith("_SoC_TOP.v"):
            continue
        p = os.path.join(vdir, f)
        with open(p, errors="ignore") as fh:
            src = fh.read()
        if "MMIO_data_memory_address" in src and re.search(r"^module\s+\w+", src, re.M):
            hits.append((p, src))
    if len(hits) != 1:
        raise RuntimeError("expected exactly one core top in %s, found %d" % (vdir, len(hits)))
    return hits[0]


def describe(family, name):
    vdir = os.path.join(RTL, family, name)
    path, src = core_file(vdir)
    module = re.search(r"^module\s+(\w+)", src, re.M).group(1)
    xlen = int(re.search(r"parameter\s+XLEN\s*=\s*(\d+)", src).group(1))
    ext = "IM" if "IM" in name else "I"
    return {
        "name": name,
        "family": family,
        "dir": vdir,
        "core_file": path,
        "core_module": module,
        "xlen": xlen,
        "ext": ext,
        "isa": "RV%d%sZicsr" % (xlen, ext),
        "incdir": os.path.join(vdir, "headers") if os.path.isdir(os.path.join(vdir, "headers")) else vdir,
    }


def all_variants():
    return [describe(f, n) for f, n in ORDER]


if __name__ == "__main__":
    print("%-24s %-24s %-5s %-4s %-14s %s" % ("VARIANT", "CORE MODULE", "XLEN", "EXT", "ISA", "HEADERS"))
    for v in all_variants():
        print("%-24s %-24s %-5d %-4s %-14s %s" % (
            v["name"], v["core_module"], v["xlen"], v["ext"], v["isa"],
            "headers/" if v["incdir"].endswith("headers") else "flat"))
