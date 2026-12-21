# Verification & Simulation Fidelity

Every single one of the 16 RV-IM100 variants is verified across five layers against independent golden references before any FPGA benchmark numbers are reported. All test harnesses and scripts live in [`../verification/`](../verification/).

## Five-Layer Verification Stack

1. **RISCOF Architectural Compliance (vs. Sail)**
   - Framework: RISCOF `1.25.3`, `riscv-arch-test 2.7.4` (`old-framework-2.x`), Sail RISC-V `0.6` C emulator as reference.
   - Compiles each test for both the DUT memory map and Sail, executes both, and compares the memory signature word for word.
   - Includes 23–28 divide-by-zero tests per division/remainder test and 585–814 operand pairs per `MULH`/`MULHSU`/`MULHU` test.
2. **Berkeley `riscv-tests`**
   - Self-checking ISA suites (`rv32ui`/`rv32um` and `rv64ui`/`rv64um`), excluding `fence_i` (`Zifencei` is not implemented).
   - Every test passes on all 16 variants except `ma_data`, which tests optional hardware misaligned-access trapping (RV-IM100 requires naturally aligned loads and stores). Covers signed division overflow (`-2^(XLEN-1) / -1`).
3. **Benchmark Self-Checks**
   - All **19 Embench-IoT** benchmarks (`09c2ed8`, `-Os`) pass their built-in verification check on all 16 variants in simulation; the 5 FPGA-deployed benchmarks also pass on hardware.
   - Every **CoreMark** FPGA run passes its CRC validation (`seedcrc`, `crclist`, `crcmatrix`, `crcstate`, `crcfinal`).
4. **AAPG Randomized Testing (vs. Sail on Identical ELFs)**
   - 20 randomly generated assembly programs per ISA (`rv32i`, `rv32im`, `rv64i`, `rv64im`), exercising arbitrary data/control/M-extension hazard interleavings.
   - Each ELF runs unmodified on both the Verilator DUT and Sail `0.20` configured with the exact SoC memory map (`verification/aapg-env/sail020/`), and the 16 KB signature (register dump + memory writes) is compared word for word. All **320 / 320** runs match identically.
5. **Directed Regression Sweeps**
   - Targeted parametric sweeps covering every corner case discovered during bring-up, varying opcodes, fetch alignment padding (`0..7` NOPs), and instruction gaps (`0..3`):
     - `mext_branch.py`: M-extension op in `ID` behind a predicted-taken branch (`768` cases on RV32IM, `1,248` on RV64IM).
     - `csr_ret.py`: speculative CSR instruction on the wrong path behind a return/jump (`1,200` cases per variant).
     - `rom_load.py`: byte/halfword/word/doubleword loads from instruction ROM across stalls and hazards (`832` cases on RV32IM, `928` on RV64IM; `416` / `464` on I-only variants without M-unit stalls).

## Summary Matrix (All 16 Variants)

Full machine-readable table: [`../results/summary/verification.csv`](../results/summary/verification.csv)

| Variant | RISCOF (vs. Sail) | `riscv-tests` | Embench (19 sim) | AAPG (vs. Sail) | Directed Cases |
|---|:---:|:---:|:---:|:---:|---:|
| `RV32I_5SP` | 38 / 38 | 40 / 41* | 19 / 19 | 20 / 20 | 1,616 / 1,616 |
| `RV32IM_5SP` | 46 / 46 | 48 / 49* | 19 / 19 | 20 / 20 | 2,800 / 2,800 |
| `RV32IM_6SP` | 46 / 46 | 48 / 49* | 19 / 19 | 20 / 20 | 2,800 / 2,800 |
| `RV32IM_7SP` | 46 / 46 | 48 / 49* | 19 / 19 | 20 / 20 | 2,800 / 2,800 |
| `RV32IM_7SP_BRAM` | 46 / 46 | 48 / 49* | 19 / 19 | 20 / 20 | 2,800 / 2,800 |
| `RV32IM_7SP_BRAM_Opt` | 46 / 46 | 48 / 49* | 19 / 19 | 20 / 20 | 2,800 / 2,800 |
| `RV32IM_8SP` | 46 / 46 | 48 / 49* | 19 / 19 | 20 / 20 | 2,800 / 2,800 |
| `RV32IM_8SP_withoutOpt` | 46 / 46 | 48 / 49* | 19 / 19 | 20 / 20 | 2,800 / 2,800 |
| `RV64I_5SP` | 50 / 50 | 52 / 53* | 19 / 19 | 20 / 20 | 1,664 / 1,664 |
| `RV64IM_5SP` | 63 / 63 | 65 / 66* | 19 / 19 | 20 / 20 | 3,376 / 3,376 |
| `RV64IM_6SP` | 63 / 63 | 65 / 66* | 19 / 19 | 20 / 20 | 3,376 / 3,376 |
| `RV64IM_7SP` | 63 / 63 | 65 / 66* | 19 / 19 | 20 / 20 | 3,376 / 3,376 |
| `RV64IM_7SP_BRAM` | 63 / 63 | 65 / 66* | 19 / 19 | 20 / 20 | 3,376 / 3,376 |
| `RV64IM_7SP_BRAM_Opt` | 63 / 63 | 65 / 66* | 19 / 19 | 20 / 20 | 3,376 / 3,376 |
| `RV64IM_8SP` | 63 / 63 | 65 / 66* | 19 / 19 | 20 / 20 | 3,376 / 3,376 |
| `RV64IM_8SP_withoutOpt` | 63 / 63 | 65 / 66* | 19 / 19 | 20 / 20 | 3,376 / 3,376 |

*\* Only `ma_data` fails in `riscv-tests` (optional hardware misaligned-access trap not implemented).*

## Hardware-to-Simulation Fidelity

Every Verilator simulator is built from the exact same core RTL that Vivado synthesizes (see `verification/scripts/prepare_rtl.py`):

- The staged simulation copy enlarges instruction ROM to 2 MB (for compliance tests like `jal-01.S` whose binary spans >1 MB), swaps `$readmemh` for `+HEX=...`, adds read-only `SIM_dmem_*` RAM taps so the testbench can maintain a byte-accurate shadow copy for signature dumps, and snoops stores to UART TX (`0x1001_0000`).
- **Zero hardware/simulation drift**: across all **80 Embench FPGA runs** (16 variants x 5 benchmarks), hardware `mcycle` and `minstret` match Verilator simulation to the **exact cycle and instruction** (0 difference). Across all 16 CoreMark board runs, `Total ticks` agrees with simulation to within **0.013%**.
- Because the core RTL is untouched and matches hardware cycle-for-cycle, internal counters (CPI stack, stall breakdown, branch misprediction counts, microkernel event penalties) live cleanly in the simulation testbench without adding any synthesis overhead to the FPGA builds.

## Scope Notes

- **Privileged suite out of scope**: `CSR_File.v` implements machine-mode `Zicsr` with 10–13 CSRs and does not include `mscratch` or `mtval`, which the `riscv-arch-test` privileged trap suite requires.
- **Binutils 2.46 note**: upstream `riscv-arch-test 2.7.4` emits `la x0, sym` inside `TEST_JALR_OP`, which binutils 2.46 rejects as illegal operands. `verification/arch-test-patches/arch_test_h_binutils246.patch` expands the `x0` case to its equivalent `auipc`/`addi` pair so `jalr-01` assembles to the identical instruction stream.
