# Verification & Simulation Environment

Standalone Verilator simulation and verification harness for all 16 RV-IM100 variants in [`../rtl/`](../rtl/).

Nothing in `rtl/` is modified by these scripts. `scripts/prepare_rtl.py` stages a simulation copy under `build/<variant>/rtl/` that enlarges the instruction ROM to 2 MB (for large compliance tests like `jal-01.S`), loads programs via `+HEX=...`, adds read-only RAM observability taps (`SIM_dmem_*`), and snoops the UART TX address (`0x1001_0000`) for test termination.

## Requirements

- **Verilator** (tested with 5.050)
- **RISC-V GNU Toolchain** (`riscv64-unknown-elf-gcc` multilib, tested with GCC 15.2.0)
- **Python 3.10+**
- Optional (depending on which suites you run):
  - **RISCOF** 1.25.3 + **riscv-arch-test** 2.7.4 (`old-framework-2.x`) + **Sail RISC-V** C emulator (`riscv_sim_RV32` / `riscv_sim_RV64`)
  - **riscv-tests** (`riscv-software-src/riscv-tests`)
  - **AAPG** (Automated Assembly Program Generator) + Sail 0.20 (`sail_riscv_sim`)
  - **Embench-IoT** (`embench/embench-iot`, commit `09c2ed8`)

## Quick Start

```bash
cd verification

# 1. List all 16 variants discovered from ../rtl/
python3 scripts/variants.py

# 2. Stage simulation RTL and build Verilator binaries
python3 scripts/prepare_rtl.py
./scripts/build_sim.sh all          # or: ./scripts/build_sim.sh RV32IM_8SP RV64IM_8SP
```

## Running the Suites

### 1. RISCOF Architectural Compliance (vs. Sail)

If you use binutils 2.46+, apply the minimal patch in `arch-test-patches/arch_test_h_binutils246.patch` to `riscv-arch-test` (`la x0, sym` expansion in `TEST_JALR_OP`).

```bash
export ARCH_TEST_SUITE=/path/to/riscv-arch-test/riscv-test-suite
export SAIL_BIN=/path/to/sail-riscv/c_emulator

python3 scripts/gen_isa_yaml.py     # optional; YAMLs are pre-generated in plugins/rv_im100/isa/
python3 scripts/run.py              # all 16 variants (or pass variant names / --group I|M)
python3 scripts/summarize.py
```

Expected: 38/38 (`RV32I`), 46/46 (`RV32IM`), 50/50 (`RV64I`), 63/63 (`RV64IM`).

### 2. Berkeley `riscv-tests`

```bash
export RVTESTS_DIR=/path/to/riscv-tests
python3 scripts/run_rvtests.py
```

Expected: all tests pass except `ma_data` (misaligned access trap is optional and not implemented; all cores require naturally aligned loads/stores).

### 3. Embench-IoT

```bash
export EMBENCH_SRC=/path/to/embench-iot
./scripts/build_embench.sh
python3 scripts/run_embench.py

# huffbench, slre, and wikisort require a 12 KB stack:
EMBENCH_OUT=build/embench_12k \
EMBENCH_LD=../benchmarks/embench/link_12KBstack.ld \
EMBENCH_ONLY="huffbench slre wikisort" ./scripts/build_embench.sh
```

Expected: 19/19 self-checking benchmarks pass on all 16 variants.

### 4. AAPG Randomized Testing (vs. Sail)

```bash
python3 scripts/gen_aapg.py --programs 20
SAIL_BIN=/path/to/sail-riscv/c_emulator python3 scripts/run_aapg.py

# Or run the identical DUT ELF directly on Sail 0.20 with the SoC memory map:
SAIL_SIM=/path/to/sail_riscv_sim python3 directed/aapg_vs_sail.py
```

### 5. Directed Regression Tests

Target pipeline corner cases across fetch alignment, operand gaps, and branch/stall interactions:

```bash
python3 directed/mext_branch.py --xlen 32 RV32IM_8SP
python3 directed/csr_ret.py     --xlen 32 RV32IM_8SP
python3 directed/rom_load.py    --xlen 32 RV32IM_8SP
```

`directed/csr_hazard.py` is also included as a diagnostic probe that characterizes the CSR-to-CSR read-after-write latency across pipeline depths (3 cycles on 5SP, 4 on 6SP–7SP, 5 on 8SP).

### 6. Microkernels & CPI Profiling

```bash
# Matched-pair microkernels for exact per-event cycle penalties
python3 microkernels/run.py --variants RV32IM_8SP
python3 microkernels/analyze.py

# Cycle-accurate CPI & stall profiling on the FPGA benchmark images
python3 scripts/profile_all.py --instr 10000000
```

## Environment Variables

| Variable | Purpose | Default |
|---|---|---|
| `VERILATOR` | Path to `verilator` binary | `verilator` (from `$PATH`) |
| `RISCV_BIN` | Directory containing `riscv64-unknown-elf-*` | `$PATH` |
| `ARCH_TEST_SUITE` | Path to `riscv-arch-test/riscv-test-suite` | `~/riscv-arch-test/riscv-test-suite` |
| `SAIL_BIN` | Directory containing `riscv_sim_RV32` / `riscv_sim_RV64` | `$PATH` |
| `SAIL_SIM` | Path to Sail 0.20 `sail_riscv_sim` binary | `sail_riscv_sim` |
| `RVTESTS_DIR` | Path to `riscv-tests` checkout | `~/riscv-tests` |
| `EMBENCH_SRC` | Path to `embench-iot` checkout | *(required for `build_embench.sh`)* |
| `AAPG` | Path to `aapg` binary | `aapg` (from `$PATH`) |
