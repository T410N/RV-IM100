# Benchmarks & Measurement Results

This page collects the full hardware measurements, ablation numbers, microkernel penalties, power estimates, and soft-core comparisons across all 16 variants. Raw FPGA UART captures live in [`../results/uart_logs/`](../results/uart_logs/) and machine-readable tables in [`../results/summary/`](../results/summary/).

## Measurement Setup

- **Board / Device**: Digilent Nexys Video — AMD Xilinx Artix-7 `XC7A200T-1SBG484C` (`-1` speed grade)
- **Tool**: AMD Vivado `2025.2`, synthesis `Flow_PerfOptimized_high`, implementation `Performance_ExplorePostRoutePhysOpt`, incremental flows disabled (`AutoIncrementalCheckpoint = 0`).
- **Compiler**: `riscv64-unknown-elf-gcc` `15.2.0` (multilib)
  - **Dhrystone 2.1**: `-O2`, 300,000 iterations, unmodified benchmark core
  - **CoreMark**: `-O2 -fno-common -funroll-loops`, 2K performance run (`HAS_FLOAT=0`). Because integer CoreMark quantizes `Iterations/Sec` by whole seconds (up to 7% error), reported CoreMark/s is computed from the exact `Total ticks` (`mcycle`) printed by CoreMark: `Iterations * f_PLL / Total_ticks`. All runs passed CRC validation.
  - **Embench-IoT** (`09c2ed8`): `-Os`, unmodified benchmark sources; board support reads `mcycle` and `minstret` around the timed region. Five benchmarks (`matmult-int`, `crc32`, `nettle-aes`, `statemate`, `md5sum`) run on the FPGA at each variant's CoreMark clock; all 19 run in cycle-accurate Verilator simulation (`huffbench`, `slre`, `wikisort` use a 12 KB stack).
- **Two synthesis configurations**:
  - **Core-only**: out-of-context synthesis with externalized memories under a `5 ns` constraint so Vivado cannot constant-propagate across ROM/RAM. All LUT/FF/DSP counts below are core-only unless labeled SoC.
  - **SoC**: full placed-and-routed system with PLL swept to the highest frequency closing positive WNS; each benchmark image is compiled for that exact PLL clock.

---

## 1. Frequency & Resources (All 16 Variants)

![Maximum frequency comparison](../results/figures/fig_fmax.png)

*(Source CSV: [`results/summary/variants.csv`](../results/summary/variants.csv))*

### RV32

| Variant | ISA | Stages | Mem | Core LUT | Core FF | DSP | SoC BRAM (Dhry/CM) | Core Fmax synth / route (MHz) | SoC Fmax Dhry (MHz) | Run Clock Dhry / CM (MHz) |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| `RV32I_5SP` | I | 5 | LUT | 2,633 | 1,194 | 0 | 0 / 0 | 58.4 / 63.6 | 45.2 | 45.0 / 45.0 |
| `RV32IM_5SP` | IM | 5 | LUT | 3,728 | 1,719 | 4 | 0 / 0 | 56.7 / 61.9 | 43.3 | 43.0 / 43.0 |
| `RV32IM_6SP` | IM | 6 | LUT | 3,812 | 1,986 | 4 | 0 / 0 | 68.5 / 77.0 | 52.2 | 51.5 / 50.0 |
| `RV32IM_7SP` | IM | 7 | LUT† | 3,151 | 2,116 | 4 | 4 / 16 | 68.9 / 79.2 | 53.2 | 53.0 / 57.5 |
| `RV32IM_7SP_BRAM` | IM | 7 | BRAM | 3,183 | 2,116 | 4 | 10 / 16 | 68.8 / 78.4 | 72.1 | 72.0 / 72.0 |
| `RV32IM_7SP_BRAM_Opt` | IM | 7 | BRAM | 2,626 | 1,847 | 4 | 10 / 16 | 93.0 / 108.9 | 91.3 | 90.9 / 92.9 |
| `RV32IM_8SP` | IM | 8 | BRAM | 2,873 | 2,278 | 4 | 10 / 16 | 105.2 / 123.7 | 122.3 | 122.0 / 125.0 |
| `RV32IM_8SP_withoutOpt` | IM | 8 | BRAM | 3,231 | 2,549 | 4 | 10 / 16 | 98.8 / 116.3 | 114.2 | 114.0 / 112.8 |

### RV64

| Variant | ISA | Stages | Mem | Core LUT | Core FF | DSP | SoC BRAM (Dhry/CM) | Core Fmax synth / route (MHz) | SoC Fmax Dhry (MHz) | Run Clock Dhry / CM (MHz) |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| `RV64I_5SP` | I | 5 | LUT | 5,648 | 2,332 | 0 | 0 / 0 | 51.3 / 51.6 | 38.0 | 38.0 / 37.5 |
| `RV64IM_5SP` | IM | 5 | LUT | 8,290 | 3,552 | 20 | 0 / 0 | 51.2 / 52.7 | 37.4 | 37.0 / 38.0 |
| `RV64IM_6SP` | IM | 6 | LUT | 8,602 | 3,947 | 20 | 0 / 0 | 64.6 / 64.9 | 44.8 | 44.0 / 45.0 |
| `RV64IM_7SP` | IM | 7 | LUT† | 7,448 | 4,173 | 20 | 2 / 8 | 64.6 / 64.7 | 49.1 | 48.6 / 47.0 |
| `RV64IM_7SP_BRAM` | IM | 7 | BRAM | 7,512 | 4,173 | 20 | 18 / 24 | 64.6 / 65.2 | 58.5 | 58.0 / 58.0 |
| `RV64IM_7SP_BRAM_Opt` | IM | 7 | BRAM | 6,505 | 3,684 | 20 | 18 / 24 | 89.2 / 92.2 | 81.1 | 81.0 / 81.0 |
| `RV64IM_8SP` | IM | 8 | BRAM | 6,980 | 4,487 | 20 | 18 / 24 | 100.7 / 104.4 | 102.4 | 102.0 / 102.0 |
| `RV64IM_8SP_withoutOpt` | IM | 8 | BRAM | 7,862 | 4,974 | 20 | 18 / 24 | 90.0 / 99.9 | 96.0 | 96.0 / 94.0 |

*† In `IM_7SP`, data RAM stays in LUTRAM while Vivado automatically infers BRAM for the synchronous instruction ROM.*

---

## 2. Throughput, Efficiency & Embench

![Dhrystone and CoreMark throughput](../results/figures/fig_throughput.png)

![Embench relative runtime](../results/figures/fig_embench.png)

*(Source CSV: [`results/summary/benchmarks.csv`](../results/summary/benchmarks.csv))*

### RV32

| Variant | Dhrystones/s | DMIPS | DMIPS/MHz | CPI (Dhry) | CoreMark/s | CoreMark/MHz | CPI (CM) | Embench FPGA Runtime (vs `IM_5SP`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `RV32I_5SP` | 87,378 | 49.7 | 1.105 | 1.178 | 48.5 | 1.078 | 1.302 | 2.137x |
| `RV32IM_5SP` | 83,820 | 47.7 | 1.109 | 1.260 | 115.2 | 2.680 | 1.334 | 1.000x |
| `RV32IM_6SP` | 97,015 | 55.2 | 1.072 | 1.305 | 120.7 | 2.413 | 1.481 | 0.879x |
| `RV32IM_7SP` | 80,669 | 45.9 | 0.866 | 1.614 | 115.6 | 2.011 | 1.776 | 0.885x |
| `RV32IM_7SP_BRAM` | 99,447 | 56.6 | 0.786 | 1.779 | 139.6 | 1.939 | 1.842 | 0.755x |
| `RV32IM_7SP_BRAM_Opt` | 121,862 | 69.4 | 0.763 | 1.833 | 177.4 | 1.911 | 1.869 | 0.599x |
| `RV32IM_8SP` | 140,229 | 79.8 | 0.654 | 2.138 | 199.2 | 1.594 | 2.240 | 0.535x |
| `RV32IM_8SP_withoutOpt` | 134,433 | 76.5 | 0.671 | 2.084 | 182.0 | 1.614 | 2.213 | 0.582x |

### RV64

| Variant | Dhrystones/s | DMIPS | DMIPS/MHz | CPI (Dhry) | CoreMark/s | CoreMark/MHz | CPI (CM) | Embench FPGA Runtime (vs `IM_5SP`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `RV64I_5SP` | 76,458 | 43.5 | 1.145 | 1.192 | 33.5 | 0.894 | 1.293 | 2.267x |
| `RV64IM_5SP` | 74,747 | 42.5 | 1.150 | 1.279 | 89.1 | 2.346 | 1.285 | 1.000x |
| `RV64IM_6SP` | 85,603 | 48.7 | 1.107 | 1.328 | 96.1 | 2.136 | 1.412 | 0.859x |
| `RV64IM_7SP` | 75,718 | 43.1 | 0.887 | 1.659 | 84.8 | 1.805 | 1.671 | 0.952x |
| `RV64IM_7SP_BRAM` | 82,386 | 46.9 | 0.808 | 1.819 | 101.3 | 1.747 | 1.727 | 0.820x |
| `RV64IM_7SP_BRAM_Opt` | 111,504 | 63.5 | 0.784 | 1.876 | 139.5 | 1.723 | 1.751 | 0.601x |
| `RV64IM_8SP` | 119,858 | 68.2 | 0.669 | 2.199 | 147.2 | 1.443 | 2.091 | 0.577x |
| `RV64IM_8SP_withoutOpt` | 115,802 | 65.9 | 0.687 | 2.142 | 137.2 | 1.460 | 2.067 | 0.615x |

### Notable Observations

- **Width vs. per-MHz efficiency**: at 8 stages, RV64 uses **2.4x** the LUTs of RV32 (`6,980` vs `2,873`), yet RV32 beats RV64 by **10.4%** in CoreMark/MHz (`1.594` vs `1.443`). That is not a CPI problem (RV64 actually has lower CoreMark CPI: `2.09` vs `2.24`), it is dynamic instruction count: RV64IM retires **18.5% more instructions per CoreMark iteration** (`331,858` vs `279,973`), mostly `W`-suffix sign-extension ops (`18.3%` of instructions). On Dhrystone, RV64IM retires `4.9%` fewer instructions (`386` vs `406`) thanks to 64-bit loads/stores, giving RV64 a slight 2.2% DMIPS/MHz lead.
- **M extension**: Dhrystone only has `0.25%` multiplies and `0.25%` divides, so adding M actually drops Dhrystone throughput by 2–4% due to the small clock drop. CoreMark (`3.4%` multiplies on RV32IM) jumps **+137% (RV32)** and **+166% (RV64)**, and Embench runtime drops by more than half.
- **5SP -> 8SP overall**: SoC clock scales by **+182% (RV32IM)** and **+174% (RV64IM)** against a **+63–72%** CPI increase, giving **+60–73%** higher Dhrystone/CoreMark throughput and **42–46%** lower Embench runtime.

---

## 3. Ablation of the 6- to 8-Stage Transitions

![Ablation of 6 to 8 stage transitions](../results/figures/fig_ablation.png)

- **`IM_6SP -> IM_7SP` (+ IO stage)**: adding `IO` alone without BRAM data memory raises CPI by ~24–25% while SoC clock barely moves, dropping Dhrystone throughput by **-16.8% (RV32)** and **-11.5% (RV64)**.
- **`IM_7SP -> IM_7SP_BRAM` (+ BRAM)**: the BRAM migration that `IO` enables jumps SoC Fmax by +35% (RV32) and +19% (RV64), recovering RV32 past 6SP (+2.5% Dhrystone, +15.7% CoreMark); RV64 Dhrystone still trails 6SP by -3.8% until RTL optimizations land.
- **`IM_7SP_BRAM -> IM_7SP_BRAM_Opt` (+ RTL opts)**: +27% (RV32) and +39% (RV64) Fmax for +3% CPI (deferred `JALR`), putting 7SP decisively ahead of 6SP (+25.6% / +30.3% Dhrystone).
- **`EXR` vs. RTL opts**: adding `EXR` to `IM_7SP_BRAM` *without* RTL opts (`IM_8SP_withoutOpt`) gains +35.2% / +40.6% Dhrystone throughput. Adding RTL opts on top of `EXR` only yields another ~4% throughput.

---

## 4. CPI Stack & Microkernel Event Penalties

![CPI stack](../results/figures/fig_cpistack.png)

Exact per-event cycle penalties measured with matched-pair microkernels (identical for RV32 and RV64 except `DIV`; source CSV: [`results/summary/microkernel_penalties.csv`](../results/summary/microkernel_penalties.csv)):

| Variant | ALU-use (gap 0) | Load-use (gap 0) | Load-use (gap 1) | MUL | DIV (RV32 / RV64) | Store | JAL | Mispred (NT→T) | Mispred (T→NT) | Predicted Taken |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `I_5SP` | 0 | 0 | 0 | - | - | 0 | 2 | 2 | 2 | 0 |
| `IM_5SP` | 0 | 0 | 0 | 4 | 36 / 68 | 0 | 2 | 2 | 2 | 0 |
| `IM_6SP` | 0 | 1 | 0 | 4 | 36 / 68 | 0 | 2 | 3 | 3 | 0 |
| `IM_7SP` | 0 | 1 | 0 | 4 | 36 / 68 | 0 | 4 | 3 | 5 | 2 |
| `IM_7SP_BRAM` | 0 | 1 | 0 | 4 | 36 / 68 | 1 | 4 | 3 | 5 | 2 |
| `IM_7SP_BRAM_Opt` | 0 | 1 | 0 | 4 | 36 / 68 | 1 | 5 | 3 | 5 | 2 |
| `IM_8SP` | 1 | 2 | 1 | 4 | 36 / 68 | 1 | 6 | 4 | 6 | 2 |
| `IM_8SP_withoutOpt` | 1 | 2 | 1 | 4 | 36 / 68 | 1 | 5 | 4 | 6 | 2 |

Notice that from 7 stages onward, misprediction penalty depends on branch direction: `NT -> T` costs 3 (7SP) or 4 (8SP) cycles, while `T -> NT` costs 5 or 6 cycles because the core already paid the 2-cycle front-end redirect for the wrongly predicted taken target.

---

## 5. Resources, Power & Area/Energy Efficiency

![Resources and SAIF power](../results/figures/fig_respower.png)

Power is estimated in Vivado `report_power` using switching activity (SAIF) captured from post-implementation netlist simulation over a 100 µs benchmark window (no SDF, so glitch power is excluded; 64–90% net annotation). These are tool estimates for relative comparison, not board-measured watts.

*(Source CSV: [`results/summary/power_area.csv`](../results/summary/power_area.csv))*

| Variant | DMIPS/kLUT | CM/kLUT | Dhry Power Total / Dyn (W) | CM/W | mJ / CM iter | µJ / Dhry iter (Total / Core) |
|---|---:|---:|---:|---:|---:|---:|
| `RV32I_5SP` | 18.9 | 18.4 | 0.329 / 0.177 | 132 | 7.56 | 3.77 / 0.82 |
| `RV32IM_5SP` | 12.8 | 30.9 | 0.324 / 0.172 | 322 | 3.11 | 3.87 / 0.84 |
| `RV32IM_6SP` | 14.5 | 31.7 | 0.349 / 0.197 | 325 | 3.07 | 3.60 / 0.81 |
| `RV32IM_7SP` | 14.6 | 36.7 | 0.317 / 0.165 | 357 | 2.80 | 3.93 / 0.63 |
| `RV32IM_7SP_BRAM` | 17.8 | 43.9 | 0.313 / 0.161 | 422 | 2.37 | 3.15 / 0.46 |
| `RV32IM_7SP_BRAM_Opt` | 26.4 | 67.6 | 0.315 / 0.163 | 514 | 1.94 | 2.58 / 0.42 |
| `RV32IM_8SP` | 27.8 | 69.3 | 0.331 / 0.195 | 602 | 1.66 | 2.36 / 0.50 |
| `RV32IM_8SP_withoutOpt` | 23.7 | 56.3 | 0.344 / 0.192 | 488 | 2.05 | 2.56 / 0.54 |
| `RV64I_5SP` | 7.7 | 5.9 | 0.368 / 0.216 | 84 | 11.96 | 4.81 / 1.43 |
| `RV64IM_5SP` | 5.1 | 10.8 | 0.353 / 0.201 | 220 | 4.56 | 4.72 / 1.27 |
| `RV64IM_6SP` | 5.7 | 11.2 | 0.370 / 0.218 | 228 | 4.38 | 4.32 / 1.34 |
| `RV64IM_7SP` | 5.8 | 11.4 | 0.358 / 0.206 | 221 | 4.53 | 4.73 / 1.36 |
| `RV64IM_7SP_BRAM` | 6.2 | 13.5 | 0.335 / 0.199 | 265 | 3.78 | 4.07 / 0.96 |
| `RV64IM_7SP_BRAM_Opt` | 9.8 | 21.4 | 0.375 / 0.222 | 308 | 3.25 | 3.36 / 0.91 |
| `RV64IM_8SP` | 9.8 | 21.1 | 0.397 / 0.244 | 314 | 3.19 | 3.31 / 1.09 |
| `RV64IM_8SP_withoutOpt` | 8.4 | 17.5 | 0.394 / 0.241 | 311 | 3.21 | 3.40 / 1.14 |

Total SoC energy per iteration keeps falling up to `IM_8SP` because fixed platform overhead (static ~0.15 W + PLL ~0.10–0.12 W) dominates total power, so finishing faster saves energy. Looking at *core-attributable* dynamic energy alone (excluding static, PLL, and I/O), `IM_7SP_BRAM_Opt` is actually the sweet spot (`0.42 µJ` RV32, `0.91 µJ` RV64) before `EXR` adds extra registers and 17% more cycles at 8 stages.

---

## 6. Comparison with Open-Source FPGA Soft Cores

All cores below were synthesized core-only with the exact same Artix-7 device, `5 ns` constraint, and Vivado `2025.2` settings, and run on the exact same Dhrystone and CoreMark binaries (RV-IM100 on the FPGA; external cores in cycle-accurate simulation with zero-wait memory; VexRiscv built without JTAG debug to match the other cores).

| Core | ISA | LUT | FF | DSP | Core Fmax synth / route (MHz) | DMIPS/MHz | CoreMark/MHz | CM/MHz per kLUT | CPI (Dhry / CM) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| PicoRV32 (registered mem.) | RV32IM | 1,726 | 1,094 | 0 | 183.2 / ≥204.5 | 0.244 | 0.555 | 0.32 | 5.72 / 6.43 |
| PicoRV32 (look-ahead mem.) | RV32IM | 1,726 | 1,094 | 0 | 183.2 / ≥204.5 | 0.327 | 0.683 | 0.40 | 4.27 / 5.23 |
| VexRiscv (full, no cache) | RV32IM | 1,465 | 898 | 4 | 136.5 / 183.2 | 1.011 | 2.496 | 1.70 | 1.38 / 1.43 |
| RVCoreP (v0.5.3) | RV32I | 1,102 | 770 | 0 | 167.0 / 176.1 | 1.229 | 1.133 | 1.03 | 1.06 / 1.24 |
| `RV32I_5SP` | RV32I | 2,633 | 1,194 | 0 | 58.4 / 63.6 | 1.105 | 1.078 | 0.41 | 1.18 / 1.30 |
| `RV32IM_5SP` | RV32IM | 3,728 | 1,719 | 4 | 56.7 / 61.9 | 1.109 | 2.680 | 0.72 | 1.26 / 1.33 |
| `RV32IM_7SP_BRAM_Opt` | RV32IM | 2,626 | 1,847 | 4 | 93.0 / 108.9 | 0.763 | 1.911 | 0.73 | 1.83 / 1.87 |
| `RV32IM_8SP` | RV32IM | 2,873 | 2,278 | 4 | 105.2 / 123.7 | 0.654 | 1.594 | 0.55 | 2.14 / 2.24 |

Being honest about where RV-IM100 stands: `RV32IM_5SP` beats VexRiscv in raw per-MHz efficiency (`1.109` vs `1.011` DMIPS/MHz, `2.680` vs `2.496` CoreMark/MHz), while FPGA-native designs like VexRiscv and RVCoreP achieve higher clocks and better LUT efficiency because their pipelines were built around FPGA primitives from day one. RV-IM100's value is the controlled single-lineage progression: every trade-off from 5 to 8 stages, 32 to 64 bits, and I to IM is isolated in plain readable Verilog.
