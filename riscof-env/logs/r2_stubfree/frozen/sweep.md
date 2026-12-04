# Step 6: stub-free SoC sweep, 32 builds (r2-rtl-freeze-3)

`SWEEP_TAG=r2_stubfree scripts/r2_soc_sweep.py --workers 4` (log `logs/r2_stubfree_sweep.log`, state `logs/sweep_exact_r2_stubfree/state.json`, per-point reports `logs/sweep_exact_r2_stubfree/<build>/f<MHz>/`, routed copies `RV-IM100_RTL/project_files/.sweep/r2_stubfree/`). R1 rule, start point Table II (`evidence/CONFIGURATIONS_perbench.csv`), every point with an image compiled for the exact PLL clock. All 32 converged with WNS >= 0; every routed copy is stub-free and reads the image of its benchmark at its converged clock.

Bold: differs from Table II (clock) or from old R2 (BRAM).

| Build | Table II | Stub-free clock | WNS | Fmax | BRAM tiles | Old R2 clock | Old R2 BRAM | Points |
|---|---|---|---|---|---|---|---|---|
| RV32IM_5SP_coremark | 43 | 43 | +0.315 | 43.590 | 0 | 43 | 0 | 1 |
| RV32IM_5SP_dhrystone | 43 | 43 | +0.185 | 43.345 | 0 | 43 | 0 | 1 |
| RV32IM_6SP_coremark | 50 | 50 | +0.206 | 50.520 | 0 | 50 | 0 | 1 |
| RV32IM_6SP_dhrystone | 51.515 | 51.515 | +0.242 | 52.165 | 0 | 51.515 | 0 | 1 |
| RV32IM_7SP_BRAM_Opt_coremark | 92 | **92.857** | +0.005 | 92.900 | 16 | 92.857 | 16 | 2 |
| RV32IM_7SP_BRAM_Opt_dhrystone | 90.909 | 90.909 | +0.053 | 91.349 | 10 | 90.909 | 10 | 1 |
| RV32IM_7SP_BRAM_coremark | 72 | 72 | +0.022 | 72.114 | 16 | 72 | 16 | 1 |
| RV32IM_7SP_BRAM_dhrystone | 72 | 72 | +0.013 | 72.067 | 10 | 72 | 10 | 1 |
| RV32IM_7SP_coremark | 57.5 | 57.5 | +0.069 | 57.729 | 16 | 57.5 | 16 | 1 |
| RV32IM_7SP_dhrystone | 53 | 53 | +0.081 | 53.229 | **4** | 53 | 0 | 1 |
| RV32IM_8SP_coremark | 122 | **125** | +0.034 | 125.534 | 16 | 125 | 16 | 3 |
| RV32IM_8SP_dhrystone | 122 | 122 | +0.023 | 122.343 | **10** | 125 | 16 | 1 |
| RV32IM_8SP_withoutOpt_coremark | 114 | **112.821** | +0.060 | 113.589 | 16 | 112.821 | 16 | 2 |
| RV32IM_8SP_withoutOpt_dhrystone | 114 | 114 | +0.013 | 114.169 | **10** | 112.821 | 16 | 1 |
| RV32I_5SP_coremark | 45 | 45 | +0.041 | 45.083 | 0 | 45 | 0 | 1 |
| RV32I_5SP_dhrystone | 45 | 45 | +0.077 | 45.156 | 0 | 45 | 0 | 1 |
| RV64IM_5SP_coremark | 38 | 38 | +0.107 | 38.155 | 0 | 38 | 0 | 1 |
| RV64IM_5SP_dhrystone | 37 | 37 | +0.300 | 37.415 | 0 | 37 | 0 | 1 |
| RV64IM_6SP_coremark | 45 | 45 | +0.001 | 45.002 | 0 | 45 | 0 | 1 |
| RV64IM_6SP_dhrystone | 44 | 44 | +0.382 | 44.752 | 0 | 44 | 0 | 1 |
| RV64IM_7SP_BRAM_Opt_coremark | 80.952 | 80.952 | +0.003 | 80.972 | 24 | 83.077 | 24 | 1 |
| RV64IM_7SP_BRAM_Opt_dhrystone | 80.952 | 80.952 | +0.020 | 81.084 | 18 | 80.952 | 18 | 1 |
| RV64IM_7SP_BRAM_coremark | 58 | 58 | +0.021 | 58.071 | 24 | 58 | 24 | 1 |
| RV64IM_7SP_BRAM_dhrystone | 58 | 58 | +0.134 | 58.454 | **18** | 58 | 24 | 1 |
| RV64IM_7SP_coremark | 47 | 47 | +0.031 | 47.069 | 8 | 47 | 8 | 1 |
| RV64IM_7SP_dhrystone | 48.611 | 48.611 | +0.190 | 49.064 | **2** | 48 | 0 | 1 |
| RV64IM_8SP_coremark | 102 | 102 | +0.005 | 102.052 | 24 | 102 | 24 | 1 |
| RV64IM_8SP_dhrystone | 102 | 102 | +0.034 | 102.355 | 18 | 102 | 18 | 1 |
| RV64IM_8SP_withoutOpt_coremark | 92 | **94** | +0.193 | 95.737 | 24 | 92 | 24 | 4 |
| RV64IM_8SP_withoutOpt_dhrystone | 96 | 96 | +0.005 | 96.046 | **18** | 96 | 24 | 1 |
| RV64I_5SP_coremark | 37.5 | 37.5 | +0.071 | 37.600 | 0 | 37.5 | 0 | 1 |
| RV64I_5SP_dhrystone | 39 | **38** | +0.000 | 38.000 | 0 | 39 | 0 | 2 |

## Clock versus Table II (5 of 32 differ; 27 unchanged)
- Higher: RV32IM_7SP_BRAM_Opt CoreMark 92 -> 92.857, RV32IM_8SP CoreMark 122 -> 125, RV64IM_8SP_withoutOpt CoreMark 92 -> 94.
- Lower: RV32IM_8SP_withoutOpt CoreMark 114 -> 112.821 (114 fails by -0.063), RV64I_5SP Dhrystone 39 -> 38 (39 fails by -0.510; 38 closes at WNS +0.000).
- The first three and RV32IM_8SP_withoutOpt CoreMark are the old R2 result too (BRAM-ROM builds: the stub changed only the ROM's INIT contents, not the netlist). RV64I_5SP Dhrystone is a LUT-ROM build whose ROM logic changed with the stub's removal.
- Cycle counts do not depend on the clock (the image's timing loop is compiled for it); the run clock changes the absolute DMIPS/CoreMark scores and the power/energy rows of these builds.

## RV64IM_8SP_withoutOpt CoreMark
92 meets (head +2.16), 94 meets (+1.74), 95 fails (-0.072), next target floor(94.355) = 94 already tried -> the loop stopped on "oscillation" before applying the R1 rule's "a tighter clock has already failed". By that rule 94 is the converged point. The routed copy held the failing 95 run, so 94 was re-implemented (`f94`, first run kept as `f94_first`): WNS +0.193, LUT 12,126, Fmax 95.737, utilization identical to the first 94 run (Vivado deterministic). State updated with a note.

## BRAM
- The stub (words 7000-7018 / 7000-7012) set the ROM depth to about 7 K words for every image. Without it the Dhrystone ROMs (about 2 K words) shrink in the four Dhrystone builds that still had it in a BRAM ROM: RV32IM_8SP and RV32IM_8SP_withoutOpt 16 -> 10 tiles, RV64IM_7SP_BRAM and RV64IM_8SP_withoutOpt 24 -> 18. Every BRAM-ROM Dhrystone build is now 10 (RV32) or 18 (RV64) tiles; the reviewer's RV64 7SP_BRAM vs 7SP_BRAM_Opt pair (24 vs 18) is 18 vs 18.
- RV32IM_7SP and RV64IM_7SP Dhrystone (LUT-ROM before, 0 tiles) now infer 4 and 2 BRAM tiles for the smaller ROM; their SoC LUTs fall by 4,552 and 1,635.
- CoreMark images (5.6 K words) already needed the deep ROM; their BRAM is unchanged.
- Old R2 RV32IM_8SP and 8SP_withoutOpt Dhrystone reproduced the CoreMark build's WNS and LUT to the last digit: both images sat in the same stub-sized BRAM ROM, so implementation saw the same netlist with different INIT values. Not an image mix-up: the old copies read `dhrystone_RV32IM_125MHz.mem` / `_112.820513MHz.mem` (1,962 words).

## SoC LUTs
LUT-ROM Dhrystone builds fall by 0.9-4.6 K LUTs (shallower ROM). RV64IM_5SP and 6SP CoreMark rise by 1.7 K and 1.6 K (the LUT-ROM is resynthesized; same image as old R2). The paper reports core-only LUT/FF/DSP, which are unchanged.
