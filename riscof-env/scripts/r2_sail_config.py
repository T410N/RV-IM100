#!/usr/bin/env python3
"""Write the Sail configs for the AAPG-vs-Sail comparison (R2 step 3).

Starts from the Sail build's own default config for the width and changes only
what the RV-IM100 SoC's execution environment fixes:
  * ISA: I, optionally M, plus Zicsr/Zicntr; everything else off (no C, so a
    2-byte-aligned target traps as on the DUT; no A/F/D/V/B, no S/U, no Sv*).
  * Memory map of the DUT, so the identical dut.elf runs unmodified on both:
    ROM 0x00000000 (2 MB, dut.ld's CODE; executable, not writable),
    RAM 0x10000000 (32 KB RV32 / 64 KB RV64, the SoC data RAM),
    tohost 0x10010000 (dut.ld's halt address; HTIF on Sail).
  * Misaligned loads/stores raise an address-misaligned exception, the DUT's
    documented EEI (D5's silent alignment is a known deviation, logged, not
    hidden).
  scripts/r2_sail_config.py <out dir>   -> sail_rv32i.json, sail_rv32im.json, sail_rv64i.json, sail_rv64im.json
"""
import json, re, sys, pathlib, copy

BUILD = pathlib.Path("/home/khwl/sail-riscv/build_sail020/config")
KEEP = {"Zicsr", "Zicntr"}
RAM = {32: 0x8000, 64: 0x10000}

def load(xlen):
    s = (BUILD / f"rv{xlen}d_v128_e32.json").read_text()
    return json.loads(re.sub(r"^\s*//.*$", "", s, flags=re.M))

def bv(v, n=64):
    return {"len": n, "value": hex(v)}

def region(base, size, attrs, exe, wr):
    a = copy.deepcopy(attrs)
    # Sail requires main memory to be writable; the read-only ROM is therefore
    # an executable, non-writable IOMemory region (stores to it fault, as the
    # DUT's ROM is not writable either)
    a.update(mem_type="MainMemory" if wr else "IOMemory", executable=exe, writable=wr, readable=True)
    # region-level misaligned_exceptions stay at the default: the global
    # memory.misaligned.exceptions below is checked first and raises
    return {"base": bv(base), "size": bv(size), "attributes": a, "include_in_device_tree": False}

def make(xlen, m):
    c = load(xlen)
    for name, e in c["extensions"].items():
        if isinstance(e, dict) and "supported" in e:
            e["supported"] = name in KEEP or (name == "M" and m)
        elif isinstance(e, dict):                      # nested, e.g. Stateen.{Smstateen,Ssstateen}
            for sub in e.values():
                if isinstance(sub, dict) and "supported" in sub:
                    sub["supported"] = False
    c["extensions"]["V"]["support_level"] = "Disabled"  # V uses support_level (the zvl* in the ISA string are only the unused vector lengths)
    main = next(r for r in c["memory"]["regions"] if r["attributes"]["mem_type"] == "MainMemory")["attributes"]
    io = next(r for r in c["memory"]["regions"] if r["attributes"]["mem_type"] == "IOMemory" and r["attributes"]["writable"])
    c["memory"]["regions"] = [
        region(0x00000000, 0x200000, main, True, False),
        region(0x10000000, RAM[xlen], main, False, True),
        {**copy.deepcopy(io), "base": bv(0x10010000), "size": bv(0x1000)},
    ]
    # the SoC has no CLINT and no interrupt-test device; no paging, so RV32 has
    # 32-bit physical addresses
    c["platform"]["clint"]["supported"] = False
    c["platform"]["simple_interrupt_generator"]["supported"] = False
    if xlen == 32:
        c["memory"]["physaddr_bits"] = 32
    # no F, no V, no S: mstatus.FS/VS are read-only zero (Sail's validity rule)
    c["base"]["mstatus"]["fs_legal_states"] = "ExtContext_Off"
    c["base"]["mstatus"]["vs_legal_states"] = "ExtContext_Off"
    mis = c["memory"]["misaligned"]["exceptions"]
    for k in ("load_store", "vector", "amo"):
        mis[k] = {"Some": "AlignmentException"}
    return c

if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    for xlen in (32, 64):
        for m in (False, True):
            p = out / f"sail_rv{xlen}i{'m' if m else ''}.json"
            p.write_text(json.dumps(make(xlen, m), indent=2) + "\n")
            print(p)
