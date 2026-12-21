# RV-IM100

<img width="900" height="512" alt="RV-IM100 Banner" src="https://github.com/user-attachments/assets/01d3e2d6-57d0-4e7e-b4a3-df2cbd42651a" />

A single-lineage family of **16 FPGA-implemented RISC-V processors** (RV32I/IM and RV64I/IM, 5 to 8 pipeline stages) written in pure Verilog, evolved step by step from [basic_RV32s](https://github.com/RISC-KC/basic_rv32s) to break past **100 MHz on a Xilinx Artix-7 FPGA** (`-1` speed grade) and measure what every architectural change actually costs.

- **RV32IM_8SP**: **122–125 MHz** SoC (`79.8 DMIPS`, `199.2 CoreMark/s`, `2,873` core LUTs)
- **RV64IM_8SP**: **102 MHz** SoC (`68.2 DMIPS`, `147.2 CoreMark/s`, `6,980` core LUTs)
- **Verified**: all 16 variants pass RISCOF (`riscv-arch-test 2.7.4`) and 320 randomized AAPG programs against the Sail golden model, plus `riscv-tests`, Embench-IoT (19/19), and directed regression suites.

---

## Introduction

After finishing [basic_RV32s](https://github.com/RISC-KC/basic_rv32s) (a classic textbook 5-stage RV32I pipeline, presented at ISOCC 2025), I wanted to take the same core further toward a faster, Linux-capable 64-bit processor ([ima_make_rv64](https://github.com/RISC-KC/ima_make_rv64)). Almost immediately I ran into a wall that textbooks gloss over: a textbook 5-stage core with forwarding, ALU, and branch resolution crammed into one `EX` cycle tops out around **37–45 MHz** on an Artix-7 FPGA.

Plenty of papers compare different open-source soft cores against each other (Rocket, VexRiscv, PicoRV32, RVCoreP), which is useful, except every core is built differently so you can never really pin down how much a single decision costs. So instead of starting from scratch, I evolved `RV32I46F_5SP` one step at a time along three axes: **datapath width (32 -> 64 bit)**, **ISA (`I` -> `IM`)**, and **pipeline depth (5 -> 8 stages)**. Keeping separate variants for the memory migration and RTL timing optimizations lets every single change be measured cleanly on real hardware.

I tried to keep this README focused and readable instead of turning it into a giant wall of text like I did in `basic_RV32s`. Everything you need to flash a board, open a Vivado project, or run Verilator is right here, and the deep dives live in [`docs/`](docs/):

- [Architecture & Lineage](docs/Architecture.md): ISA extensions, 5-to-8 stage evolution, CSR table, memory map, and module naming notes
- [Timing Closure](docs/Timing_Closure.md): the 13 iterative RTL optimizations that got 7-stage from 16.1 ns down to 11.4 ns, and why `EXR` was still needed for 100 MHz
- [Verification](docs/Verification.md): RISCOF, `riscv-tests`, AAPG vs. Sail, directed regressions, and hardware-to-simulation fidelity
- [Benchmarks & Full Results](docs/Benchmarks_and_Results.md): all 16 variants across Dhrystone, CoreMark, Embench-IoT, ablation, CPI stack, microkernels, SAIF power, and soft-core comparison

### Contents

- [Repository Layout](#repository-layout)
- [Design Rules & Architecture](#design-rules--architecture)
- [FPGA Results](#fpga-results)
- [Verification Summary](#verification-summary)
- [Getting Started](#getting-started)
- [Known Limitations](#known-limitations)
- [Roadmap & Acknowledgments](#roadmap--acknowledgments)

---

## Repository Layout

The repo is laid out so you can clone it (or grab a release) and either flash a bitstream right away, open any Vivado project directly, or run the Verilator verification flow without hunting down external files.

```text
RV-IM100/
├── rtl/            # Clean standalone Verilog RTL for all 16 variants (RV32s/ and RV64s/)
├── projects/       # 128 clean Vivado 2025.2 projects (16 core-only + 112 SoC builds, no build junk)
├── benchmarks/     # Bare-metal Dhrystone 2.1, CoreMark, Embench-IoT harness, and verified .mem images
├── verification/   # Standalone Verilator harness (RISCOF, riscv-tests, AAPG, Embench, directed, microkernels)
├── bitstreams/     # 112 ready-to-flash Digilent Nexys Video .bit files + SHA-256 manifests
├── results/        # Raw FPGA UART captures, summary CSVs, and result plots (PNG)
└── docs/           # Architecture, timing closure, verification, benchmark docs, and block diagrams
```

---

## Design Rules & Architecture

Three rules held across the entire lineage:

1. **One change per step.** Do not touch the parent architecture unless correctness demands it, so every delta stays attributable.
2. **Chase frequency first (100 MHz RV64 target).** When area or CPI fights clock speed, bias toward breaking the critical path on Artix-7 `-1`.
3. **Derive RV32 from RV64.** Every RV32 variant is narrowed down from the finished RV64 design, so both widths share identical pipeline control, hazard logic, and forwarding paths.

### The 16 Variants

Each step below exists in both **RV32** and **RV64** (`8 x 2 = 16`). Two extra variants (`IM_7SP` and `IM_8SP_withoutOpt`) are included specifically as ablation points to separate the `IO` stage from BRAM migration, and the `EXR` stage from the RTL timing optimizations.

| Variant (RV32 / RV64) | ISA | Stages | Memories | RTL Opts | What Changed |
|---|---|---:|---|---|---|
| `I_5SP` | `I_Zicsr` | 5 (`IF-ID-EX-MEM-WB`) | LUTRAM | - | Base 5-stage pipeline from `basic_RV32s` (widened to 64-bit for RV64) |
| `IM_5SP` | `IM_Zicsr` | 5 | LUTRAM | - | + 3-stage DSP multiplier (4 / 20 DSPs) and iterative restoring divider |
| `IM_6SP` | `IM_Zicsr` | 6 (`...-EX-BR-...`) | LUTRAM | - | + `BR` stage splitting branch resolution out of `EX` |
| `IM_7SP` *(ablation)* | `IM_Zicsr` | 7 (`IF-IO-ID-...`) | LUTRAM† | - | + `IO` front-end stage & synchronous reset, keeping LUTRAM data memory |
| `IM_7SP_BRAM` | `IM_Zicsr` | 7 | BRAM | No | Migrated instruction ROM and byte-banked data RAM to Block RAM |
| `IM_7SP_BRAM_Opt` | `IM_Zicsr` | 7 | BRAM | Yes | + 13 iterative RTL timing opts (12 on RV32): forwarding pre-reg, one-hot MUX, pre-comp/deferral |
| `IM_8SP` | `IM_Zicsr` | 8 (`...-ID-EXR-EX-...`) | BRAM | Yes | + `EXR` stage registering hazard/forwarding/operand selection before the ALU |
| `IM_8SP_withoutOpt` *(ablation)* | `IM_Zicsr` | 8 | BRAM | No | `IM_8SP` with the 7-stage RTL timing opts removed |

*† In `IM_7SP`, Vivado automatically infers BRAM for the synchronous instruction ROM while data RAM remains in LUTRAM.*

### 8-Stage Core & SoC Block Diagrams

![8-stage RV64IM core block diagram](docs/diagrams/RV64IM_8SP_simplified.png)
*Simplified block diagram of `RV64IM_8SP` (`IF-IO-ID-EXR-EX-BR-MEM-WB`). Click for full resolution, or check [`docs/diagrams/`](docs/diagrams/) for 5/6/7/8-stage signal-level diagrams.*

<img width="881" height="492" alt="RV-IM100 SoC Configuration" src="https://github.com/user-attachments/assets/2cd12f08-c8c4-4d52-9d15-96de29993ad9" />

*SoC wrapper used on the Digilent Nexys Video board: `PLLE2_ADV` clock generator, 32 KB instruction ROM, 32 KB (RV32) / 64 KB (RV64) data RAM, MMIO UART TX (`115200` 8N1), and button/LED GPIO.*

<details>
<summary>Quick heads-up on legacy Verilog module names</summary>

Because RV32 variants were derived by narrowing the completed RV64 RTL and deeper stages were forked from shallower ones, some internal module names and `.xpr` project filenames still carry earlier names (for instance, `RV32IM_5SP` uses module name `RV64IM72F5SP` with `XLEN = 32`). Always go by the directory name under `rtl/` and `projects/`. The full mapping table is in [`docs/Architecture.md`](docs/Architecture.md#legacy-module-naming-note).

</details>

---

## FPGA Results

All hardware numbers below were measured on a **Digilent Nexys Video** (`AMD Artix-7 XC7A200T-1SBG484C`, `-1` speed grade) using **Vivado 2025.2** (`Flow_PerfOptimized_high` / `Performance_ExplorePostRoutePhysOpt`, incremental disabled) and **GCC 15.2.0**.

- **Core LUT / FF / DSP** and **Core Fmax** come from out-of-context core-only synthesis under a 5 ns constraint (so Vivado cannot optimize logic away through the ROM/RAM).
- **SoC Fmax**, **DMIPS**, and **CoreMark/s** come from full placed-and-routed bitstreams running on the board, using each build's exact PLL frequency and CoreMark's `Total ticks` (`mcycle`) counter.

![Fmax across all 16 variants](results/figures/fig_fmax.png)

![Dhrystone and CoreMark throughput across all 16 variants](results/figures/fig_throughput.png)

### RV32 Summary

| Variant | Core LUT | Core FF | DSP | Core Fmax (MHz) | SoC Fmax Dhry (MHz) | Run Clock Dhry / CM (MHz) | DMIPS | DMIPS/MHz | CoreMark/s | CoreMark/MHz | Embench Runtime (vs `IM_5SP`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `RV32I_5SP` | 2,633 | 1,194 | 0 | 58.4 | 45.2 | 45.0 / 45.0 | 49.7 | 1.105 | 48.5 | 1.078 | 2.14x |
| `RV32IM_5SP` | 3,728 | 1,719 | 4 | 56.7 | 43.3 | 43.0 / 43.0 | 47.7 | 1.109 | 115.2 | 2.680 | 1.00x |
| `RV32IM_6SP` | 3,812 | 1,986 | 4 | 68.5 | 52.2 | 51.5 / 50.0 | 55.2 | 1.072 | 120.7 | 2.413 | 0.88x |
| `RV32IM_7SP` | 3,151 | 2,116 | 4 | 68.9 | 53.2 | 53.0 / 57.5 | 45.9 | 0.866 | 115.6 | 2.011 | 0.89x |
| `RV32IM_7SP_BRAM` | 3,183 | 2,116 | 4 | 68.8 | 72.1 | 72.0 / 72.0 | 56.6 | 0.786 | 139.6 | 1.939 | 0.76x |
| `RV32IM_7SP_BRAM_Opt` | 2,626 | 1,847 | 4 | 93.0 | 91.3 | 90.9 / 92.9 | 69.4 | 0.763 | 177.4 | 1.911 | 0.60x |
| `RV32IM_8SP` | 2,873 | 2,278 | 4 | 105.2 | 122.3 | 122.0 / 125.0 | 79.8 | 0.654 | 199.2 | 1.594 | 0.54x |
| `RV32IM_8SP_withoutOpt` | 3,231 | 2,549 | 4 | 98.8 | 114.2 | 114.0 / 112.8 | 76.5 | 0.671 | 182.0 | 1.614 | 0.58x |

### RV64 Summary

| Variant | Core LUT | Core FF | DSP | Core Fmax (MHz) | SoC Fmax Dhry (MHz) | Run Clock Dhry / CM (MHz) | DMIPS | DMIPS/MHz | CoreMark/s | CoreMark/MHz | Embench Runtime (vs `IM_5SP`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `RV64I_5SP` | 5,648 | 2,332 | 0 | 51.3 | 38.0 | 38.0 / 37.5 | 43.5 | 1.145 | 33.5 | 0.894 | 2.27x |
| `RV64IM_5SP` | 8,290 | 3,552 | 20 | 51.2 | 37.4 | 37.0 / 38.0 | 42.5 | 1.150 | 89.1 | 2.346 | 1.00x |
| `RV64IM_6SP` | 8,602 | 3,947 | 20 | 64.6 | 44.8 | 44.0 / 45.0 | 48.7 | 1.107 | 96.1 | 2.136 | 0.86x |
| `RV64IM_7SP` | 7,448 | 4,173 | 20 | 64.6 | 49.1 | 48.6 / 47.0 | 43.1 | 0.887 | 84.8 | 1.805 | 0.95x |
| `RV64IM_7SP_BRAM` | 7,512 | 4,173 | 20 | 64.6 | 58.5 | 58.0 / 58.0 | 46.9 | 0.808 | 101.3 | 1.747 | 0.82x |
| `RV64IM_7SP_BRAM_Opt` | 6,505 | 3,684 | 20 | 89.2 | 81.1 | 81.0 / 81.0 | 63.5 | 0.784 | 139.5 | 1.723 | 0.60x |
| `RV64IM_8SP` | 6,980 | 4,487 | 20 | 100.7 | 102.4 | 102.0 / 102.0 | 68.2 | 0.669 | 147.2 | 1.443 | 0.58x |
| `RV64IM_8SP_withoutOpt` | 7,862 | 4,974 | 20 | 90.0 | 96.0 | 96.0 / 94.0 | 65.9 | 0.687 | 137.2 | 1.460 | 0.62x |

### A Few Takeaways From the Numbers

- **Pipelining paid off overall, but not at every step.** Going from `IM_5SP` to `IM_8SP` pushes clocks up by **174–182%** while CPI climbs **63–72%**, giving **+60–73%** higher Dhrystone/CoreMark throughput and **42–46%** faster Embench runtimes. Core LUTs actually *drop* by 16–23% thanks to synchronous reset and cleaner forwarding. On the flip side, adding the `IO` stage alone (`IM_7SP`) regresses throughput by up to 17% until BRAM and RTL optimizations arrive.
- **Settle your pipeline stages before spending weeks tuning RTL timing.** On 7 stages, our 13 RTL optimizations buy +27–39% Fmax. Once the `EXR` stage exists at 8 stages (`IM_8SP_withoutOpt` -> `IM_8SP`), those same optimizations only add ~7% Fmax and ~4% throughput because both fixes shorten the exact same forwarding-to-ALU path.
- **RV32 wins CoreMark/MHz even against RV64.** At 8 stages, RV64 costs 2.4x the LUTs yet trails RV32 by 10.4% in CoreMark/MHz. That's not a CPI problem (RV64 CPI is actually slightly better): RV64IM retires **18.5% more dynamic instructions** per CoreMark iteration, mostly W-suffix sign-extension ops. If your workload doesn't need 64-bit addressing or 64-bit integers, RV32 is clearly the better FPGA trade-off.

For the full breakdown (ablation plots, CPI stack, microkernel event penalties, SAIF power/energy, raw UART logs, and side-by-side numbers against PicoRV32, VexRiscv, and RVCoreP), see [`docs/Benchmarks_and_Results.md`](docs/Benchmarks_and_Results.md) and [`results/`](results/).

---

## Verification Summary

Every variant was verified in Verilator using the exact same RTL that Vivado synthesizes (no core edits), and hardware `mcycle`/`minstret` counts match Verilator **to the exact cycle** across all 80 Embench FPGA runs (and within 0.013% on CoreMark).

| Suite | Reference / Check | Result (all 16 variants) |
|---|---|---|
| **RISCOF** (`riscv-arch-test 2.7.4`) | Sail RISC-V C emulator | **Pass**: 38/38 (RV32I), 46/46 (RV32IM), 50/50 (RV64I), 63/63 (RV64IM) |
| **Berkeley `riscv-tests`** | Self-checking ISA suite | **Pass**: all except `ma_data` (misaligned access trap not implemented) |
| **Embench-IoT** (`09c2ed8`) | Built-in self-check | **19 / 19** pass in sim; **80 / 80** exact cycle match on FPGA |
| **AAPG Randomized Tests** | Sail `0.20` on identical ELF | **320 / 320** word-for-word signature match (20 programs/ISA) |
| **Directed Regressions** | 5-stage ref / oracle | **Pass**: up to 2,800 (RV32IM) and 3,376 (RV64IM) corner cases per core |

Full details are in [`docs/Verification.md`](docs/Verification.md).

---

## Getting Started

```bash
git clone https://github.com/T410N/RV-IM100.git
cd RV-IM100
```

### 1. Try It Right Away on a Digilent Nexys Video (Pre-Built Bitstreams)

If you have a Nexys Video board and just want to see the results live without waiting on Vivado:

1. Open Vivado Hardware Manager and program any `.bit` file from [`bitstreams/dhrystone_coremark/`](bitstreams/dhrystone_coremark/) or [`bitstreams/embench/`](bitstreams/embench/) (check [`bitstreams/MANIFEST.csv`](bitstreams/MANIFEST.csv) for exact clocks and SHA-256 hashes).
2. Connect a serial terminal to the Nexys Video USB-UART at **115200 baud, 8N1, LF**.
3. Press the start button on the board. The benchmark runs and prints its output directly over UART (compare against [`results/uart_logs/`](results/uart_logs/)).

### 2. Open & Rebuild in Vivado (2025.2)

All 128 Vivado projects (16 core-only + 112 SoCs) are under [`projects/`](projects/) with relative paths and build/checkpoint artifacts stripped out:

- Core-only projects (externalized memories): `projects/RV32s/cores/<variant>/` and `projects/RV64s/cores/<variant>/`
- Full SoC projects (Dhrystone, CoreMark, and 5 Embench benchmarks): `projects/RV32s/SoCs/` and `projects/RV64s/SoCs/`
- Just standalone Verilog sources (if you're using another simulator or FPGA vendor): [`rtl/`](rtl/)

Just open the `.xpr` in Vivado 2025.2 and run Synthesis / Implementation / Generate Bitstream. Auto-incremental checkpoints are disabled in every project so builds reproduce cleanly.

### 3. Run Verilator Simulation & Verification

You need **Verilator** (tested on 5.050), **Python 3.10+**, and `riscv64-unknown-elf-gcc` (multilib, tested on GCC 15.2.0).

```bash
cd verification

# List all 16 variants discovered from ../rtl/
python3 scripts/variants.py

# Stage simulation RTL and build Verilator simulators
python3 scripts/prepare_rtl.py
./scripts/build_sim.sh RV32IM_8SP RV64IM_8SP   # or: ./scripts/build_sim.sh all

# Run directed regression tests (no external repo needed)
python3 directed/mext_branch.py --xlen 32 RV32IM_8SP
python3 directed/csr_ret.py     --xlen 32 RV32IM_8SP
python3 directed/rom_load.py    --xlen 32 RV32IM_8SP
```

For RISCOF vs. Sail, `riscv-tests`, AAPG, Embench-IoT, microkernels, and CPI profiling, see [`verification/README.md`](verification/README.md).

### 4. Compile Your Own Bare-Metal Program or Benchmark

If you want to compile custom C code for any RV-IM100 SoC, match this memory map in your linker script:

```ld
MEMORY
{
    ROM (rx)  : ORIGIN = 0x00000000, LENGTH = 32K
    RAM (rw)  : ORIGIN = 0x10000000, LENGTH = 32K   /* 64K on RV64 */
}
```

MMIO addresses:
- `UART TX`: `0x1001_0000` (store a byte with `sb` to send a character)
- `UART STATUS`: `0x1001_0004`

See [`benchmarks/README.md`](benchmarks/README.md) for exact `make` commands to regenerate Dhrystone, CoreMark, or Embench `.mem` images at any PLL frequency.

---

## Known Limitations

A few things to keep in mind before dropping one of these cores into another project:

- **Aligned memory accesses only.** Loads and stores must be naturally aligned; hardware misaligned-access trapping is not implemented.
- **CSR-to-CSR spacing.** Writing a CSR from a general-purpose register works normally, but reading the *same* CSR right after a write isn't interlocked (leave 3 instructions on 5SP, 4 on 6SP–7SP, and 5 on 8SP).
- **Machine-mode `Zicsr` only.** No `mscratch`, `mtval`, supervisor mode, interrupts, caches, or `Zifencei` yet.
- **Simple branch predictor.** All 16 cores share a single global 2-bit counter on purpose so branch-predictor changes wouldn't muddy the pipeline comparison. Replacing it with a BTB/gshare predictor is one of the easiest wins if you want more IPC out of the 8-stage core.

---

## Roadmap & Acknowledgments

- [x] Evolve `RV32I46F_5SP` across RV32/RV64, I/IM, and 5–8 pipeline stages (16 variants)
- [x] Close timing past 100 MHz on Artix-7 `-1` (`RV64IM_8SP` at 102 MHz, `RV32IM_8SP` at 122–125 MHz)
- [x] Verify all 16 variants with RISCOF, `riscv-tests`, Embench-IoT, AAPG vs. Sail, and directed tests
- [x] Release standalone RTL, clean Vivado projects, pre-built bitstreams, UART logs, and verification harness
- [ ] Full trap/interrupt support (timer interrupt, misaligned access, `mscratch`/`mtval`)
- [ ] Stronger branch predictor (gshare / BTB), caches, and C / A / B extensions toward running a full OS (continuing in [ima_make_rv64](https://github.com/RISC-KC/ima_make_rv64))

Built on top of [basic_RV32s](https://github.com/RISC-KC/basic_rv32s). Thanks to [@ChoiCube84](https://github.com/ChoiCube84) for working through the original base pipeline with me, and to everyone in the RISC-V open-source ecosystem whose tools (Verilator, RISCOF, Sail, Embench, AAPG) made proper verification possible.

## License

MIT License. See [LICENSE](LICENSE).
