# Benchmarks

Bare-metal benchmark ports and pre-built Verilog `.mem` images used for all FPGA and simulation measurements. All binaries are built with `riscv64-unknown-elf-gcc` (tested with GCC 15.2.0, multilib) against the SoC memory map (`ROM` at `0x0000_0000`, `RAM` at `0x1000_0000`, UART TX at `0x1001_0000`).

## Layout

- `dhrystone/`
  - `rv32/` — RV32 bare-metal Dhrystone 2.1 port (`-O2`, 300,000 iterations)
  - `rv64/` — RV64 bare-metal Dhrystone 2.1 port (`-O2`, 300,000 iterations)
  - `images/` — Pre-built `.mem` images matched to each variant's exact PLL clock
- `coremark/`
  - `rv32/` — RV32 bare-metal CoreMark port (`-O2 -fno-common -funroll-loops`, 2K performance run)
  - `rv64/` — RV64 bare-metal CoreMark port (`-O2 -fno-common -funroll-loops`, 2K performance run)
  - `images/` — Pre-built `.mem` images matched to each variant's exact PLL clock
- `embench/`
  - Bare-metal board-support layer (`boardsupport.c`, `crt_embench.S`, `main_fpga.c`, `uart_fpga.c`) and linker scripts (`link.ld` with 4 KB stack; `link_12KBstack.ld` for `huffbench`, `slre`, and `wikisort`) for upstream [Embench-IoT](https://github.com/embench/embench-iot) (`09c2ed8`, compiled `-Os`)
  - `images/<isa>/` — Pre-built FPGA `.mem` images for the five board-measured benchmarks (`matmult-int`, `crc32`, `nettle-aes`, `statemate`, `md5sum`) across `rv32i`, `rv32im`, `rv64i`, and `rv64im`

## Building an Image

Because Dhrystone and CoreMark use the CPU frequency as a compile-time constant (`HZ` / `EE_TICKS_PER_SEC`), pass the target PLL frequency in Hz when building:

```bash
# Example: RV64IM Dhrystone at 102 MHz
cd benchmarks/dhrystone/rv64
make clean && make CPU_FREQ_HZ=102000000 verilog

# Example: RV32IM CoreMark at 125 MHz
cd benchmarks/coremark/rv32
make clean && make CPU_FREQ_HZ=125000000 verilog

# For I-only variants (no M extension), override ARCH_FLAGS:
make clean && make ARCH_FLAGS="-march=rv32i_zicsr -mabi=ilp32" CPU_FREQ_HZ=45000000 verilog
```

You can also use `verification/scripts/build_image_exact.sh <variant> <coremark|dhrystone> <MHz>` to generate clock-matched images automatically.

For Embench-IoT (which reads `mcycle` and `minstret` directly and is therefore clock-independent), clone `embench-iot` and run `verification/scripts/build_embench.sh` with `EMBENCH_SRC=/path/to/embench-iot`.
