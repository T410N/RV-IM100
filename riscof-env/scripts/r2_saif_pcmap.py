#!/usr/bin/env python3
"""R2: where did each SAIF capture window fall?  (PC samples -> functions)

saif_v2.sh logs the PC every 10 us through the capture window.  For each R2
capture (saif_r2/<v>_<b>/xsim.log) the board image's ELF is rebuilt in a scratch
copy with the flags of scripts/build_image_exact.sh at the build's exact clock
(logs/sweep_exact_r2/state.json), checked byte-for-byte against the .mem the
sweep project loads ($readmemh of Instruction_Memory.v), and the samples are
mapped to functions with the ELF symbol table.  A window in a spin loop or in
startup code shows up here.  The PC bus can be narrower than XLEN when Vivado
drops constant low bits; the shift that puts every sample on a 4-byte-aligned
address inside .text is used and reported.

    scripts/r2_saif_pcmap.py [KEY ...]   -> logs/r2_saif_pcmap.csv
"""
import bisect, collections, csv, hashlib, json, os, pathlib, re, shutil, subprocess, sys

ENV = pathlib.Path(__file__).resolve().parent.parent
SAIF = os.environ.get("SAIF_DIR", "saif_r2")   # R2 v3 captures: SAIF_DIR=saif_r3
TAG = os.environ.get("SWEEP_TAG", "r2")       # stub-free: SWEEP_TAG=r2_stubfree SAIF_DIR=saif_stubfree
ROOT = ENV.parent
BM = ROOT / "benchmarks"
TMP = pathlib.Path(os.environ.get("PCMAP_TMP", "/tmp/rv-im100/r2_pcmap"))
PATH = "/opt/riscv/bin:" + os.path.expanduser("~/riscv32i-elf/bin") + ":" + os.environ["PATH"]
NM = "/opt/riscv/bin/riscv64-unknown-elf-nm"
SKIP = re.compile(r"\.cache/|\.runs/|\.gen/|\.ip_user_files/|\.sim/")


def image_of(key):
    proj = ROOT / "RV-IM100_RTL/project_files/.sweep" / TAG / key
    for f in proj.rglob("Instruction_Memory.v"):
        if SKIP.search(str(f)):
            continue
        m = re.search(r'\$readmemh\("\./([^"]+)"', f.read_text(errors="replace"))
        if m:
            hits = [p for p in proj.rglob(m.group(1)) if not SKIP.search(str(p))]
            return hits[0] if hits else None
    return None


def build_elf(var, bench, mhz):
    isa = {"RV64I_": "rv64i", "RV64IM": "rv64im", "RV32I_": "rv32i", "RV32IM": "rv32im"}[var[:6]]
    abi = "lp64" if "64" in isa else "ilp32"
    if "64" in isa:
        d = "Coremark_baremetal" if bench == "coremark" else "Dhrystone2.1_baremetal_RV64"
    else:
        d = "coremark_rv32i_port" if bench == "coremark" else "dhrystone_rv32i_port"
    wd = TMP / f"{var}_{bench}"
    shutil.rmtree(wd, ignore_errors=True)
    shutil.copytree(BM / d, wd)
    env = dict(os.environ, PATH=PATH)
    subprocess.run("make clean", shell=True, cwd=wd, capture_output=True, env=env)
    hz = int(round(mhz * 1e6))
    subprocess.run(f'make CPU_FREQ_HZ={hz} ARCH_FLAGS="-march={isa}_zicsr -mabi={abi}" '
                   f'ASFLAGS="-march={isa}_zicsr -mabi={abi} -Wa,-march={isa}_zicsr" '
                   f'FLAGS_STR="\\"-O2 -march={isa}_zicsr -mabi={abi} -fno-common -funroll-loops\\"" verilog',
                   shell=True, cwd=wd, capture_output=True, env=env)
    t = "coremark" if bench == "coremark" else "dhrystone"
    return wd / f"{t}.elf", wd / f"{t}.mem"


def q_width(netlist):
    """Width of ProgramCounter's Q output in a netlist, or None."""
    inside = False
    with open(netlist, errors="replace") as f:
        for line in f:
            if line.startswith("module ProgramCounter"):
                inside = True
            elif inside and line.startswith("endmodule"):
                return None
            elif inside:
                m = re.match(r"\s*output \[(\d+):0\]Q;", line)
                if m:
                    return int(m.group(1)) + 1
    return None


def symtab(elf):
    out = subprocess.run([NM, "-n", str(elf)], capture_output=True, text=True).stdout
    s = [(int(p[0], 16), p[2]) for p in (l.split() for l in out.splitlines()) if len(p) == 3 and p[1] in "tT"]
    return [a for a, _ in s], [n for _, n in s]


def main():
    state = json.load(open(ENV / f"logs/sweep_exact_{TAG}/state.json"))
    keys = sys.argv[1:] or sorted(k for k in state if (ENV / SAIF / k / "power_saif.rpt").is_file())
    rows = []
    for key in keys:
        log = ENV / SAIF / key / "xsim.log"
        if not log.is_file():
            continue
        txt = log.read_text(errors="replace")
        pcs = [int(x, 16) for x in re.findall(r"^PC t=\S+ us pc=([0-9a-fA-F]+)", txt, re.M)]
        var, bench = key.rsplit("_", 1)
        mhz = state[key]["history"][-1]["clk"]
        row = dict(key=key, clock_mhz=f"{mhz:.6f}", samples=len(pcs))
        img = image_of(key)
        elf, mem = build_elf(var, bench, mhz)
        same = img is not None and mem.is_file() and \
            hashlib.md5(mem.read_bytes()).hexdigest() == hashlib.md5(img.read_bytes()).hexdigest()
        row["image"] = img.name if img else ""
        row["elf_matches_image"] = same
        if not pcs or not same:
            row["verdict"] = "no PC samples" if not pcs else "ELF does not reproduce the image"
            rows.append(row); print(row); continue
        addr, name = symtab(elf)
        lo, hi = addr[0], addr[-1] + 0x1000
        # The shift comes from the netlist, not from guessing: Vivado drops constant low PC
        # bits, so ProgramCounter's Q is narrower than XLEN and Q[0] holds PC bit (XLEN - width).
        # (Guessing from alignment picked shift 0 on RV32IM_6SP, whose Q[30:0] is PC[31:1].)
        xlen = 64 if var.startswith("RV64") else 32
        pp = ENV / SAIF / key / "pcport.txt"
        if pp.is_file():
            # v3: rebuild each PC from the netlist's per-bit map (bus bit j holds PC bit i).
            # The bus can skip PC bits (RV64IM_6SP Dhrystone: PC[5], [10], [12] are on other
            # nets), so no single shift is right.  Bits not on the bus are unknown: every
            # completion inside .text is tried, and a sample names all the functions it can be.
            import itertools, saif_pcport
            bus = pp.read_text().rstrip("\n").rsplit(None, 2)[0]
            bm = saif_pcport.pc_bitmap(ENV / SAIF / key / "netlist.v", bus)
            unk = [i for i in range(2, xlen) if i not in bm.values()]   # PC[1:0] = 0 (no C)
            fn, bad = [], 0
            for r in pcs:
                known = sum(((r >> j) & 1) << i for j, i in bm.items())
                cands = set()
                for bits in itertools.product((0, 1), repeat=len(unk)):
                    a = known | sum(b << i for b, i in zip(bits, unk))
                    if lo <= a < hi and a % 4 == 0:
                        k = bisect.bisect_right(addr, a) - 1
                        cands.add(name[k])
                        # The PC is the fetch PC: it runs past a function's final `ret` into the
                        # next symbol before the jump redirects it (RV32IM_7SP Dhrystone: samples
                        # at printf+0, right after strcpy, and uart_putchar+0, after Func_2).
                        # The first two words of a symbol also count as the one before it.
                        if k > 0 and a - addr[k] <= 4:
                            cands.add(name[k - 1])
                if not cands:
                    bad += 1; continue
                fn.append("|".join(sorted(cands)))
            c = collections.Counter(fn)
            row.update(pc_shift="bitmap", pc_mask=("unknown PC bits " + ",".join(map(str, unk))) if unk else "",
                       distinct_pcs=len(set(pcs)), functions="; ".join(f"{k} {v}" for k, v in c.most_common()))
            idle = {"_exit", "exit", "_start", "__libc_init_array"}
            if bad:
                row["verdict"] = f"SUSPECT: {bad} samples outside .text"
            elif len(set(pcs)) <= 2 or set(c) <= idle:
                row["verdict"] = "SUSPECT: " + ("PC frozen" if len(set(pcs)) == 1 else "idle/startup")
            else:
                row["verdict"] = "in benchmark code"
            rows.append(row); print(key, row["verdict"], "|", row["functions"]); continue
        # v1/v2 captures (no pcport.txt): Q is taken as the top `width` PC bits
        width = q_width(ENV / SAIF / key / "netlist.v")
        if width is None:
            row["verdict"] = "no ProgramCounter Q port in netlist"; rows.append(row); print(row); continue
        shift = xlen - width
        mask = None
        if not all(lo <= (p << shift) < hi for p in pcs):
            # PC bits above the ROM set: seen only with SDF annotation (RV32IM_6SP, bits 28-30)
            mask = ((1 << hi.bit_length()) - 1) >> shift
            pcs = [p & mask for p in pcs]
        if not all(lo <= (p << shift) < hi and (p << shift) % 4 == 0 for p in pcs):
            row["verdict"] = "samples outside .text"; rows.append(row); print(row); continue
        fn = [name[bisect.bisect_right(addr, p << shift) - 1] for p in pcs]
        c = collections.Counter(fn)
        idle = {"_exit", "exit", "_start", "__libc_init_array"}
        row.update(pc_shift=shift, pc_mask=hex(mask) if mask else "", distinct_pcs=len(set(pcs)),
                   functions="; ".join(f"{k} {v}" for k, v in c.most_common()),
                   verdict="IDLE/STARTUP" if set(c) <= idle or len(set(pcs)) <= 2 else "in benchmark code")
        if row["verdict"] != "in benchmark code" or len(set(pcs)) <= 2:
            row["verdict"] = "SUSPECT: " + ("PC frozen" if len(set(pcs)) == 1 else "idle/startup")
        elif mask:
            # a correct run never sets PC bits above the ROM: the netlist simulation has gone astray
            row["verdict"] = "SUSPECT: PC high bits set (functions after masking)"
        rows.append(row); print(key, row["verdict"], "|", row["functions"])
    out = ENV / "logs" / f"r2_{SAIF}_pcmap.csv" if SAIF != "saif_r2" else ENV / "logs/r2_saif_pcmap.csv"
    fields = ["key", "clock_mhz", "image", "elf_matches_image", "samples", "pc_shift", "pc_mask", "distinct_pcs", "functions", "verdict"]
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    print("wrote", out)


if __name__ == "__main__":
    main()
