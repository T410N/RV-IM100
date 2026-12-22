# Architecture Overview

RV-IM100 evolves a single 5-stage RV32I processor ([basic_RV32s](https://github.com/RISC-KC/basic_rv32s), `RV32I46F_5SP`) across three axes: datapath width (`RV32` -> `RV64`), ISA extension (`I` -> `IM`), and pipeline depth (`5` -> `8` stages).

Instead of building separate architectures for each point, every variant comes from the previous one by changing one thing at a time. That makes it possible to see what each structural change or timing optimization actually costs and buys.

## Design Rules

Three rules guided all 16 variants:

1. **Change one thing per step.** Keep the parent architecture intact unless a change is strictly required for functional correctness, so deltas stay attributable.
2. **Prioritize frequency (100 MHz RV64 target).** When there is a trade-off between area/CPI and clock speed, lean toward breaking the critical path to get an RV64IM SoC past 100 MHz on an Artix-7 (`-1` speed grade).
3. **Derive RV32 from RV64.** Every RV32 variant is reduced from the completed RV64 design by narrowing `XLEN`, so both widths share the same pipeline control, forwarding network, and hazard logic.

## Lineage (16 Variants)

Every variant below exists in both RV32 and RV64 (`8 x 2 = 16`). Two extra variants (`IM_7SP` and `IM_8SP_withoutOpt`) isolate individual changes inside the 7- and 8-stage transitions:

```text
I_5SP
  └── + M extension (MUL, DIV) ──► IM_5SP
        └── + BR stage (EX/BR split) ──► IM_6SP
              └── + IO stage, sync reset (still LUTRAM) ──► IM_7SP          [ablation]
                    └── memories -> BRAM ──► IM_7SP_BRAM
                          └── + RTL timing opts ──► IM_7SP_BRAM_Opt
                                └── + EXR stage ──► IM_8SP
                                      └── - RTL timing opts ──► IM_8SP_withoutOpt  [ablation]
```

### Legacy Module Naming Note

Because each variant was branched directly from its parent RTL (and RV32 from RV64), some internal Verilog module names and Vivado `.xpr` filenames still carry names from an earlier step (for example, `RV32IM_5SP` instantiates a core module named `RV64IM72F5SP` with `XLEN = 32`, and several 6/7-stage SoC tops keep the name `RV64IM72F5SPSoCTOP`). The directory name under `rtl/` and `projects/` is always the true variant.

| Variant | ISA | Stages | Core Top Module | SoC Top Module | Memories | RTL Opts |
|---|---|---:|---|---|---|---|
| `RV32I_5SP` | `RV32I_Zicsr` | 5 | `RV32I46F5SPMMIO` | `RV32I46F5SPMMIOSoCTOP` | LUT | - |
| `RV32IM_5SP` | `RV32IM_Zicsr` | 5 | `RV64IM72F5SP` (`XLEN=32`) | `RV32IM72F5SPSoCTOP` | LUT | - |
| `RV32IM_6SP` | `RV32IM_Zicsr` | 6 | `RV64IM72F6SP` (`XLEN=32`) | `RV64IM72F5SPSoCTOP` | LUT | - |
| `RV32IM_7SP` | `RV32IM_Zicsr` | 7 | `RV32IM72F7SP` | `RV32IM72F7SPSoCTOP` | LUT (ROM inferred BRAM) | - |
| `RV32IM_7SP_BRAM` | `RV32IM_Zicsr` | 7 | `RV32IM72F7SP` | `RV64IM72F5SPSoCTOP` | BRAM | No |
| `RV32IM_7SP_BRAM_Opt` | `RV32IM_Zicsr` | 7 | `RV32IM72F7SP` | `RV32IM72F7SPSoCTOP` | BRAM | Yes |
| `RV32IM_8SP` | `RV32IM_Zicsr` | 8 | `RV32IM72F8SP` | `RV32IM72F8SPSoCTOP` | BRAM | Yes |
| `RV32IM_8SP_withoutOpt` | `RV32IM_Zicsr` | 8 | `RV32IM72F8SP` | `RV32IM72F8SPSoCTOP` | BRAM | No |
| `RV64I_5SP` | `RV64I_Zicsr` | 5 | `RV64I59F5SP` | `RV64I59F5SPSoCTOP` | LUT | - |
| `RV64IM_5SP` | `RV64IM_Zicsr` | 5 | `RV64IM72F5SP` | `RV64IM72F5SPSoCTOP` | LUT | - |
| `RV64IM_6SP` | `RV64IM_Zicsr` | 6 | `RV64IM72F6SP` | `RV64IM72F5SPSoCTOP` | LUT | - |
| `RV64IM_7SP` | `RV64IM_Zicsr` | 7 | `RV64IM72F6SP` | `RV64IM72F5SPSoCTOP` | LUT (ROM inferred BRAM) | - |
| `RV64IM_7SP_BRAM` | `RV64IM_Zicsr` | 7 | `RV64IM72F6SP` | `RV64IM72F5SPSoCTOP` | BRAM | No |
| `RV64IM_7SP_BRAM_Opt` | `RV64IM_Zicsr` | 7 | `RV64IM72F6SP` | `RV64IM72F5SPSoCTOP` | BRAM | Yes |
| `RV64IM_8SP` | `RV64IM_Zicsr` | 8 | `RV64IM72F8SP` | `RV64IM72F8SPSoCTOP` | BRAM | Yes |
| `RV64IM_8SP_withoutOpt` | `RV64IM_Zicsr` | 8 | `RV64IM72F8SP` | `RV64IM72F8SPSoCTOP` | BRAM | No |

---

## ISA Extensions

### 1. XLEN Expansion (RV32I -> RV64I)

Starting from `RV32I46F_5SP`, expanding `XLEN` to 64 bits keeps the same module structure (no new modules added) and updates four places:

- **Decoder & Control Unit**: decode `OP-IMM-32` (`ADDIW`, `SLLIW`, `SRLIW`, `SRAIW`) and `OP-32` (`ADDW`, `SUBW`, `SLLW`, `SRLW`, `SRAW`).
- **ALU Controller**: accept 6-bit shift amounts (`shamt[5:0]`) for 64-bit shifts while keeping 5-bit shifts for W-suffix instructions.
- **ALU**: split into parallel 32-bit (`ALU_WORD`) and 64-bit (`ALU_DWORD`) datapaths; top-level `ALU` selects the output and handles sign extension for W-suffix ops.
- **Byte Enable Logic**: add doubleword load/store (`LD`, `SD`) and zero-extended word load (`LWU`), while keeping `LW` sign-extended to 64 bits.

### 2. M Extension (Integer Multiply & Divide)

The M extension adds `MUL`, `MULH`, `MULHSU`, `MULHU`, `DIV`, `DIVU`, `REM`, `REMU` on RV32, plus `MULW`, `DIVW`, `DIVUW`, `REMW`, `REMUW` on RV64.

- **Multiplier** (`Multiplier_WORD`, `Multiplier_DWORD`): 3-stage pipelined unit targeting FPGA DSP48 blocks (`use_dsp` attribute). Stage 1 registers operands and converts to unsigned magnitudes; Stage 2 computes the unsigned product in DSPs; Stage 3 applies sign correction. On RV64, 64x64 multiplication is decomposed into four parallel 32x32 DSP multipliers (20 DSP48s total vs. 4 on RV32) and accumulated in Stage 3. Latency: **4 cycles** (stalls pipeline via Hazard Unit).
- **Divider** (`Divider_WORD`, `Divider_DWORD`): iterative restoring divider with a combined remainder-quotient shift register and a 4-state FSM. Runs 32 iterations for word division and 64 iterations for doubleword division (**36 cycles** on RV32, **68 cycles** on RV64). Handles divide-by-zero and signed overflow (`-2^(XLEN-1) / -1`) in registered logic.

During any multi-cycle multiply or divide, `ALU_Controller` tracks in-flight status so the operation is not re-triggered, and `Hazard_Unit` stalls the pipeline until completion.

---

## Pipeline Evolution

### 5-Stage Base Pipeline (`I_5SP`, `IM_5SP`)

![Base 5-stage simplified diagram](diagrams/RV32I46F_simplified.png)

*Full signal-level diagram: [RV32I46F_5SP.R10.png](diagrams/RV32I46F_5SP.R10.png)*

- **IF**: Program Counter, asynchronous-read instruction ROM, 2-bit global saturating branch predictor
- **ID**: Instruction Decoder, Control Unit, Register File, CSR File, Immediate Generator
- **EX**: Forwarding MUXs, ALU (and M-extension units in `IM_5SP`), Branch Logic
- **MEM**: Byte Enable Logic, distributed-RAM (LUTRAM) Data Memory
- **WB**: Register File write-back

Because forwarding, ALU execution, and branch resolution all run in a single EX cycle, the 5-stage core achieves very high per-MHz efficiency (`1.11` DMIPS/MHz, `2.68` CoreMark/MHz on `RV32IM_5SP`). The downside is a long combinational critical path in EX (`22.6 ns` on RV32IM, `26.6 ns` on RV64IM), capping SoC clocks around 37–43 MHz.

### 6-Stage Pipeline (`IM_6SP`): Splitting Branch Resolution (`BR`)

![6-stage diagram](diagrams/RV32I46F_6SP_without_MMIO.drawio.png)

Stages: `IF -> ID -> EX -> BR -> MEM -> WB`

Inserting `EX/BR` registers the ALU result and zero flag, moving `Branch_Logic` into its own `BR` stage. This cuts the EX->PC critical path and raises core-only Fmax from `56.7 -> 68.5 MHz` (RV32IM) and `51.2 -> 64.6 MHz` (RV64IM), at the cost of +1 cycle on branch mispredictions (`2 -> 3` cycles) and 1-cycle load-use stalls (`0 -> 1` cycle).

### 7-Stage Pipeline (`IM_7SP`, `IM_7SP_BRAM`, `IM_7SP_BRAM_Opt`): Front-End Sync (`IO`) & BRAM

![7-stage diagram](diagrams/RV32I46F_7SP_handmade_noMMIO.drawio.png)

Stages: `IF -> IO -> ID -> EX -> BR -> MEM -> WB`

After the EX/BR split, asynchronous LUTRAM reads were still sitting inside the timing paths and burning huge amounts of LUTs (over 10k LUTs on RV32, 20k+ on RV64). Switching to synchronous FPGA Block RAM (BRAM) fixes both, but BRAM returns data one cycle after the address is presented:

- **Instruction side**: we add an `IO` (Instruction Order) stage between `IF` and `ID` so PC and instruction stay aligned without stalling every single fetch.
- **Data side**: no extra stage is needed. The registered ALU result in `BR` acts as an early address one cycle before `MEM`, hiding BRAM read latency for loads. Stores take one extra cycle (`write_done`) so a back-to-back load sees the written data.
- **Synchronous reset**: starting at 7 stages, pipeline register resets become synchronous and are routed through `Hazard_Unit` as flushes. That lets Vivado map flush logic onto flip-flop synchronous reset pins instead of LUTs, dropping core LUTs by ~13–17% on its own.

To see each piece separately:
- `IM_7SP` adds the `IO` stage and synchronous reset while keeping LUTRAM data memory. On its own, adding `IO` adds 2 cycles to predicted-taken branches and 2 cycles to jumps/refills without speeding up the core, so throughput actually drops.
- `IM_7SP_BRAM` migrates the memories to byte-banked BRAM, jumping SoC Fmax from `53.2 -> 72.1 MHz` (RV32) and `49.1 -> 58.5 MHz` (RV64) and cutting SoC LUTs by more than half.
- `IM_7SP_BRAM_Opt` applies 13 targeted RTL timing optimizations (12 on RV32) without changing the stage count, pushing SoC Fmax to `91.3 MHz` (RV32) and `81.1 MHz` (RV64). See [Timing_Closure.md](Timing_Closure.md) for the step-by-step breakdown.

### 8-Stage Pipeline (`IM_8SP`, `IM_8SP_withoutOpt`): Operand Resolution Stage (`EXR`)

![8-stage simplified diagram](diagrams/RV64IM_8SP_simplified.png)

*Full handmade signal-level diagram: [RV32I46F_8SP_handmade_noMMIO_withWatermark.drawio.png](diagrams/RV32I46F_8SP_handmade_noMMIO_withWatermark.drawio.png)*

Stages: `IF -> IO -> ID -> EXR -> EX -> BR -> MEM -> WB`

Even after the 7-stage RTL optimizations, hazard detection (~2 ns), forwarding/operand MUXing (~2 ns), and the 64-bit ALU (~4 ns) still sat serially in EX, putting a hard ceiling around ~90 MHz on RV64.

Inserting `EXR` (Execute Ready) between `ID` and `EX` moves hazard detection, forwarding selection, and source MUXing into `EXR` and registers the resolved operands before the ALU. `EX` is now just the ALU.

- **Gain**: SoC Fmax reaches **122.3 MHz** (CoreMark build runs at **125 MHz**) on RV32IM and **102.4 MHz** (runs at **102 MHz**) on RV64IM, clearing the 100 MHz target on Artix-7 `-1`.
- **Cost**: introducing `EXR` creates an **execution-use hazard** (1-cycle stall on every back-to-back ALU-to-ALU register dependency, since the producer in `EX` hasn't registered its result yet) and widens load-use to 2 cycles (gap 0) / 1 cycle (gap 1).
- `IM_8SP_withoutOpt` strips the 7-stage RTL optimizations back out of the 8-stage core so you can compare structural pipelining vs. RTL restructuring directly.

---

## SoC Architecture, Memory Map & CSRs

Every SoC wraps the core with:
- **PLL Clock Generator** (`clk_wiz_0`, single `PLLE2_ADV`) deriving the exact target core frequency from the Nexys Video 100 MHz oscillator
- **Instruction ROM** (32 KB, initialized via `$readmemh`)
- **Data RAM** (8,192 words: **32 KB** on RV32, **64 KB** on RV64; LUTRAM on `5SP`/`6SP`/`7SP`, 4 or 8 byte-banked 8 KB BRAMs on `7SP_BRAM*`/`8SP*`)
- **MMIO Interface + UART TX** (`115200` baud, 8N1; `BAUD_DIV` matched per build clock)
- **Button / LED GPIO** (button starts execution; LEDs show standby state and retired opcode)

### Memory Map

| Region | Address Range | Size / Notes |
|---|---|---|
| Instruction ROM | `0x0000_0000` – `0x0000_7FFF` | 32 KB (read-only; `.rodata` loads bypass to ROM) |
| Data RAM | `0x1000_0000` – `0x1000_7FFF` (RV32) / `0x1000_FFFF` (RV64) | 32 KB (RV32) / 64 KB (RV64) |
| UART TX | `0x1001_0000` | Byte store (`sb`) transmits one character |
| UART Status | `0x1001_0004` | TX busy / ready status |

### Supported CSRs (Machine Mode, `Zicsr`)

| CSR | Address | Width / Access | Notes |
|---|---|---|---|
| `mstatus` | `0x300` | RW (MPP fixed `2'b11`) | Machine mode only |
| `misa` | `0x301` | Read-only (WARL) | `RV32I`/`RV32IM`/`RV64I`/`RV64IM` |
| `mtvec` | `0x305` | RW (WARL, direct mode) | Reset value `0x0000_6D60`; software installs handler |
| `mepc` | `0x341` | RW (WARL) | Exception PC |
| `mcause` | `0x342` | RW (WLRL) | Exception / trap cause |
| `mcycle` / `mcycleh` | `0xB00` / `0xB80` | RO | Cycle counter (`mcycleh` on RV32 only) |
| `minstret` / `minstreth` | `0xB02` / `0xB82` | RO | Retired non-NOP instruction counter (`minstreth` on RV32 only) |
| `mvendorid` | `0xF11` | RO | Vendor ID |
| `marchid` | `0xF12` | RO | Architecture ID |
| `mimpid` | `0xF13` | RO | Implementation ID (RV32 only) |
| `mhartid` | `0xF14` | RO | Hardware thread ID (single hart) |

### Practical Caveats & Limitations

- **Aligned memory accesses only**: loads and stores must be naturally aligned; hardware misaligned-access trapping is not implemented (software/benchmarks obey alignment).
- **CSR-to-CSR spacing**: register-to-CSR writes forward normally, but back-to-back reads of the same CSR right after a CSR write are not interlocked. Leave 3 instructions on 5SP, 4 on 6SP–7SP, and 5 on 8SP between a `csrw` and a subsequent `csrr` of the same CSR.
- **Branch predictor**: a single global 2-bit saturating counter is kept across all 16 variants on purpose so every benchmark difference reflects the pipeline/ISA change rather than a smarter predictor.
- **No caches / no supervisor mode**: all variants are bare-metal M-mode in-order cores with on-chip ROM/RAM.
