# Step 7: SAIF v3 power of the 32 stub-free builds

`SWEEP_TAG=r2_stubfree SAIF_DIR=saif_stubfree scripts/r2_saif_v3.sh -P 6` (log `logs/r2_stubfree_saif.log`, captures `saif_stubfree/<build>/`). v3 method (zero-delay netlist, no SDF, PC bus from the netlist), the R1 timeline (release 70 us, UART fast-forward, 100 us window from 1200 us). Every netlist is written from the build's own stub-free routed run (`NETLIST_SRC=none`; `saif_v3.sh` would otherwise reuse the old R2 netlist from `saif_r2/`).

## Validity (all 32)
- Window accepted on the first try (UART delta 0), 0 timing violations, power report with read_saif coverage 64-90 %.
- `scripts/r2_saif_pcmap.py` (`logs/r2_saif_stubfree_pcmap.csv`): the image ELF rebuilt at the exact clock equals the loaded .mem for all 32; every window is in benchmark code.
- `scripts/r2_saif_rtlmap.py` (`logs/r2_saif_stubfree_rtlmap.csv`): **32/32 MATCH**: the functions the netlist executes in the window are those the RTL retires in the same cycle range.

## Table
`SWEEP_TAG=r2_stubfree SAIF_DIR=saif_stubfree scripts/r2_power_collect.py` -> `logs/r2_power_r2_stubfree/{r2_saif_power,r2_energy,e4_equal_bram}.csv` (cycles per iteration from `logs/r2_iter/per_iteration_r2.csv`: the simulation RTL is unchanged).

## Versus the old R2 (v3, with stub)
- **Identical to the last digit** (total, core-attributable, energy) for the 10 builds whose netlist and clock did not change: RV32IM_7SP_BRAM, RV32IM_7SP_BRAM_Opt (both benchmarks), RV32IM_7SP, RV32IM_8SP, RV32IM_8SP_withoutOpt CoreMark, RV64IM_8SP (both), RV64IM_7SP_BRAM_Opt Dhrystone. The flow reproduces. Other RV64 BRAM CoreMark builds move by -0.6 % to -0.9 % (resynthesis), RV64IM_7SP_BRAM_Opt CoreMark by -6.7 % (83.077 -> 80.952 MHz, Table II start).
- **LUT-ROM Dhrystone builds** (5SP, 6SP, 7SP): core-attributable power -5.5 % to -40.5 %; the stub had stretched the LUT ROM to 7 K words, and that logic switched on every fetch. RV32I_5SP -40.5 %, RV32IM_7SP -29.2 %, RV32IM_6SP -28.8 %, RV32IM_5SP -22.2 %, RV64I_5SP -20.4 % (clock 39 -> 38).
- **BRAM-ROM Dhrystone builds that lost 6 tiles**: RV32IM_8SP -27.1 % (also 125 -> 122 MHz), RV32IM_8SP_withoutOpt -20.9 %, RV64IM_7SP_BRAM -7.1 %, RV64IM_8SP_withoutOpt -6.4 %.
- **RV64IM_5SP and 6SP CoreMark**: +6.5 % and +7.2 % (resynthesized LUT ROM, +1.7 K / +1.6 K SoC LUTs, same image).

## The reviewer's comparisons, now native at equal BRAM (Dhrystone energy per iteration)
| Step | BRAM | Core-attributable | CPU instance | E4 prediction (stub-patched copies) |
|---|---|---|---|---|
| RV64 7SP_BRAM -> 7SP_BRAM_Opt | 18 -> 18 | -4.6 % | -3.4 % | -4.6 % / -3.4 % |
| RV64 8SP_withoutOpt -> 8SP | 18 -> 18 | -4.1 % | -3.4 % | -4.1 % / -3.4 % |
| RV32 7SP_BRAM_Opt -> 8SP | 10 -> 10 | +19.3 % | +19.9 % | +19.8 % / +20.5 % (8SP at 125 MHz there, 122 here) |

The stub-free builds confirm the E4 equal-BRAM result: the as-built R1/old-R2 differences (-11.3 %, -10.2 %, +62.9 % CPU instance) were mostly the stub's BRAM.
