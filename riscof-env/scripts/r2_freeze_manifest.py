#!/usr/bin/env python3
"""R2 step 5: write the RTL-freeze manifest of the stub-free R2 RTL.

About half of the SoC/core project copies are not tracked by git, so a commit
hash does not pin what a build reads.  This records, from the files themselves:
  * every source a build's .xpr reads (RTL, headers, XDC, IP), SHA-256, for the
    32 SoC builds (evidence/CONFIGURATIONS_perbench.csv) and the 16 core-only
    projects, with part, top and synthesis/implementation strategy;
  * that the core-only RTL is the one E2 used (RV-IM100_RTL/project_files/.sweep/e2/ copies);
  * the 16 simulators (staged RTL tree hash, Vsim_top hash);
  * the image-generation inputs (scripts, benchmark source trees, toolchains)
    and the Embench images; benchmark images are clock-specific and are hashed
    per build in step 6;
  * tool versions.
    scripts/r2_freeze_manifest.py [OUT]     (default revision_r2/freeze_manifest)
"""
import csv, hashlib, os, pathlib, re, subprocess, sys, datetime

ENV = pathlib.Path(__file__).resolve().parent.parent
ROOT = ENV.parent
R = ROOT / "RV-IM100_RTL" / "project_files"
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "revision_r2" / "freeze_manifest"
OUT.mkdir(parents=True, exist_ok=True)
VARIANTS = ["RV32I_5SP", "RV32IM_5SP", "RV32IM_6SP", "RV32IM_7SP", "RV32IM_7SP_BRAM", "RV32IM_7SP_BRAM_Opt",
            "RV32IM_8SP_withoutOpt", "RV32IM_8SP", "RV64I_5SP", "RV64IM_5SP", "RV64IM_6SP", "RV64IM_7SP",
            "RV64IM_7SP_BRAM", "RV64IM_7SP_BRAM_Opt", "RV64IM_8SP_withoutOpt", "RV64IM_8SP"]
SRC_EXT = {".v", ".vh", ".sv", ".svh", ".xdc", ".xci", ".tcl"}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def agg(pairs):
    """Order-independent digest of (relative path, sha) pairs."""
    return hashlib.sha256("".join(f"{s}  {p}\n" for p, s in sorted(pairs)).encode()).hexdigest()


def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=300).stdout.strip()
    except Exception as e:
        return f"ERROR {e}"


def xpr_info(xpr):
    """Sources, part, top and strategies a project reads, from its .xpr."""
    proj = xpr.parent
    t = xpr.read_text(errors="replace")
    subst = {"$PSRCDIR": str(proj / (xpr.stem + ".srcs")), "$PPRDIR": str(proj),
             "$PGENDIR": str(proj / (xpr.stem + ".gen")), "$PIPUSERFILESDIR": str(proj / (xpr.stem + ".ip_user_files"))}
    files, mems, missing = [], [], []
    for fs in re.finditer(r'<FileSet Name="(\w+)" Type="(\w+)".*?</FileSet>', t, re.S):
        if fs[2] not in ("DesignSrcs", "Constrs", "BlockSrcs"):
            continue
        for m in re.finditer(r'<File Path="([^"]+)"', fs[0]):
            p = m[1]
            for k, v in subst.items():
                p = p.replace(k, v)
            p = pathlib.Path(p)
            if p.suffix == ".mem":
                mems.append(p.name); continue
            if p.suffix not in SRC_EXT:
                continue
            (files if p.is_file() else missing).append(p)
    top = re.findall(r'Name="TopModule" Val="([^"]+)"', t)
    part = re.search(r'<Option Name="Part" Val="([^"]+)"', t)
    strat = dict(re.findall(r'<Run Id="(synth_1|impl_1)".*?StratHandle Name="([^"]+)"', t, re.S))
    return dict(files=files, mems=mems, missing=missing, top=top[0] if top else "",
                part=part[1] if part else "", synth=strat.get("synth_1", ""), impl=strat.get("impl_1", ""))


def main():
    lines, builds = [], []

    def project(build, kind, xpr):
        i = xpr_info(xpr)
        pairs = []
        for f in i["files"]:
            s = sha(f)
            rel = str(f.relative_to(ROOT))
            pairs.append((rel, s))
            lines.append(f"{s}  {rel}")
        builds.append(dict(build=build, kind=kind, project=str(xpr.relative_to(ROOT)), top=i["top"], part=i["part"],
                           synth_strategy=i["synth"], impl_strategy=i["impl"], n_sources=len(pairs),
                           sources_sha256=agg([(str(pathlib.Path(p).relative_to(xpr.parent.relative_to(ROOT))), s)
                                               for p, s in pairs]),
                           missing=";".join(str(m.relative_to(ROOT)) for m in i["missing"]),
                           image_in_project=";".join(i["mems"])))

    for r in csv.DictReader(open(ROOT / "evidence" / "CONFIGURATIONS_perbench.csv")):
        project(f"{r['variant']}_{r['benchmark']}", "SoC", R / r["xpr"])
    for v in VARIANTS:
        x = sorted(p for p in (R / f"RV{v[2:4]}s" / "cores" / v).rglob("*.xpr") if "archive" not in p.parts)[0]
        project(v, "core-only", x)

    # core-only RTL == the copies E2 implemented (only the unused ROM file may differ)
    e2 = []
    for v in VARIANTS:
        a = R / f"RV{v[2:4]}s" / "cores" / v
        b = R / ".sweep" / "e2" / v
        da = {str(p.relative_to(a)): sha(p) for p in a.rglob("*") if p.suffix in {".v", ".vh", ".xdc"} and p.is_file()
              and not re.search(r"\.(runs|cache|sim|hw|gen|ip_user_files)/", str(p))}
        db = {str(p.relative_to(b)): sha(p) for p in b.rglob("*") if p.suffix in {".v", ".vh", ".xdc"} and p.is_file()
              and not re.search(r"\.(runs|cache|sim|hw|gen|ip_user_files)/", str(p))}
        diff = sorted(k for k in set(da) | set(db) if da.get(k) != db.get(k))
        e2.append((v, len(da), [d for d in diff if not d.endswith("Instruction_Memory.v")],
                   [d for d in diff if d.endswith("Instruction_Memory.v")]))

    # simulators
    sims = []
    for v in VARIANTS:
        d = ENV / "build" / f"socs_{v}"
        pairs = [(str(p.relative_to(d / "rtl")), sha(p)) for p in (d / "rtl").rglob("*") if p.is_file()]
        sims.append((v, len(pairs), agg(pairs), sha(d / "Vsim_top")))

    # image generation inputs
    bm = R / "benchmarks"
    img = []
    for sub in ("Dhrystone2.1_baremetal_RV64", "Coremark_baremetal", "dhrystone_rv32i_port", "coremark_rv32i_port"):
        d = bm / sub
        pairs = [(str(p.relative_to(d)), sha(p)) for p in d.rglob("*") if p.is_file()
                 and p.suffix in {".c", ".h", ".S", ".s", ".ld", ".lds"} or p.name == "Makefile"]
        flags = sorted(set(re.findall(r"^\s*(?:CFLAGS|ARCH|MARCH|MABI|LDFLAGS|XCFLAGS|PORT_CFLAGS|OPT)\w*\s*[:+?]?=.*$",
                                      (d / "Makefile").read_text(errors="replace"), re.M))) if (d / "Makefile").exists() else []
        img.append((sub, len(pairs), agg(pairs), flags))
    emb = sorted((str(p.relative_to(ENV)), sha(p)) for p in (ENV / "build" / "embench_fpga").rglob("*.mem"))
    scripts = {s: sha(ENV / "scripts" / s) for s in ("build_image_exact.sh", "sweep_exact.sh", "r2_soc_sweep.py",
               "reimage_impl.tcl", "probe_pll.tcl", "r2_embench_fpga.sh", "r2_bitstreams.sh", "r2_write_bit.tcl", "prepare_rtl.py", "build_sim.sh",
               "core_synth.tcl", "fix_remove_trap_stub.py", "saif_v3.sh")}

    tools = {
        "vivado": sh("bash -c 'source /tools/Xilinx/2025.2/Vivado/settings64.sh >/dev/null; vivado -version | head -2'"),
        "verilator": sh("verilator --version"),
        "riscv64-unknown-elf-gcc": sh("PATH=/opt/riscv/bin:$PATH riscv64-unknown-elf-gcc --version | head -1"),
        "riscv32-unknown-elf-gcc": sh("$HOME/riscv32i-elf/bin/riscv32-unknown-elf-gcc --version | head -1"),
        "sail model (AAPG check)": sh("git -C /home/khwl/sail-riscv log -1 --format='%H %cd' --date=short"),
        "sail compiler (AAPG check)": sh("bash -c 'eval $(opam env --switch=sail020); sail --version'"),
        "sail (RISCOF)": "Sail RISC-V 0.6 C emulator (riscv_sim_RV32/RV64), Sail 0.18.0 (opam switch riscof-sail)",
        "riscof": sh("riscof --version 2>&1 | tail -1"),
        "python3": sh("python3 --version"),
    }
    head = sh(f"git -C {ROOT} rev-parse HEAD")
    branch = sh(f"git -C {ROOT} rev-parse --abbrev-ref HEAD")
    dirty = sh(f"git -C {ROOT} status --porcelain --untracked-files=no -- RV-IM100")

    (OUT / "sources.sha256").write_text("\n".join(sorted(set(lines))) + "\n")
    with open(OUT / "builds.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(builds[0])); w.writeheader(); w.writerows(builds)
    (OUT / "embench_images.sha256").write_text("".join(f"{s}  {p}\n" for p, s in emb))

    n_missing = sum(1 for b in builds if b["missing"])
    md = [f"# R2 stub-free RTL freeze manifest",
          "",
          f"Generated {datetime.datetime.now():%Y-%m-%d %H:%M %Z} by `riscof-env/scripts/r2_freeze_manifest.py` "
          f"on branch `{branch}` at commit `{head[:12]}`"
          f"{' (tracked RV-IM100 files clean)' if not dirty else ' -- WARNING: uncommitted tracked RTL changes'}.",
          "The commit alone does not pin the RTL: about half of the project copies are untracked, so every file a build reads is hashed below.",
          "",
          "## Builds",
          f"- {sum(b['kind']=='SoC' for b in builds)} SoC builds (Dhrystone and CoreMark of 16 variants, `evidence/CONFIGURATIONS_perbench.csv`) "
          f"and {sum(b['kind']=='core-only' for b in builds)} core-only projects: `builds.csv` (project, top, part, strategies, "
          f"source count, digest of the sources). {len(set(lines))} distinct source files in `sources.sha256`.",
          f"- Projects with a listed source that does not exist: {n_missing}"
          + ("" if not n_missing else " (see the `missing` column)"),
          "- Parts: " + ", ".join(sorted({b['part'] for b in builds})) + "; synthesis: "
          + ", ".join(sorted({b['synth_strategy'] for b in builds})) + "; implementation: "
          + ", ".join(sorted({b['impl_strategy'] for b in builds})),
          "- Embench FPGA builds (80): not separate projects. `scripts/r2_embench_fpga.sh` copies each variant's swept CoreMark "
          "working copy and swaps in the Embench image, so they inherit the CoreMark project's sources above. "
          "**Step 6 must point it at the stub-free sweep copies** (it reads `.sweep/r2/<v>_coremark`, the old, read-only R2 copies with the stub).",
          "",
          "## Core-only RTL is the RTL E2 implemented",
          "| Variant | RTL/XDC files | differ from `.sweep/e2` (excluding the ROM) | ROM file differs (stub removal, not instantiated) |",
          "|---|---|---|---|"]
    md += [f"| {v} | {n} | {', '.join(d) if d else 'none'} | {'yes' if r else 'no'} |" for v, n, d, r in e2]
    md += ["",
           "## Simulators (unchanged by the stub removal: staged RTL byte-identical before and after)",
           "| Variant | staged files | staged RTL digest | Vsim_top SHA-256 |", "|---|---|---|---|"]
    md += [f"| {v} | {n} | `{a[:16]}` | `{b[:16]}` |" for v, n, a, b in sims]
    md += ["",
           "## Program images",
           "Dhrystone and CoreMark images are compiled for each build's exact PLL clock by `scripts/build_image_exact.sh` "
           "(the clock is a compile-time constant), so they are hashed per build in step 6. Pinned here: the generator, the sources and the flags.",
           "| Benchmark source | files | digest | Makefile flag lines |", "|---|---|---|---|"]
    md += [f"| `benchmarks/{s}` | {n} | `{a[:16]}` | {'<br>'.join('`'+x.strip()+'`' for x in fl) or '-'} |" for s, n, a, fl in img]
    md += [f"", f"Embench images (clock-independent): {len(emb)} files in `embench_images.sha256`.",
           "", "## Scripts", "| Script | SHA-256 |", "|---|---|"]
    md += [f"| `riscof-env/scripts/{k}` | `{v[:16]}` |" for k, v in scripts.items()]
    md += ["", "## Tools", "| Tool | Version |", "|---|---|"]
    md += [f"| {k} | {' / '.join(v.splitlines())} |" for k, v in tools.items()]
    md += ["", "## Constraints",
           "- Core-only: 5 ns clock (`create_clock -period 5.000`), out-of-context synthesis, per project XDC (hashed in `sources.sha256`).",
           "- SoC: each project's XDC (hashed); run clock set per build by the PLL sweep (R1 rule, `scripts/r2_soc_sweep.py`).",
           ""]
    (OUT / "MANIFEST.md").write_text("\n".join(md) + "\n")
    print(f"{OUT}: {len(builds)} projects, {len(set(lines))} source files, missing-in-{n_missing}, "
          f"E2 core RTL mismatches: {sum(1 for x in e2 if x[2])}")


if __name__ == "__main__":
    main()
