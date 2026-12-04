# Step 6 pilot: first implementation after the freeze (r2-rtl-freeze-3)

`SWEEP_TAG=r2_stubfree scripts/r2_soc_sweep.py --workers 2 --only RV64IM_7SP_BRAM_dhrystone RV64IM_7SP_BRAM_Opt_dhrystone`
(log `logs/r2_stubfree_pilot_sweep.log`, state `logs/sweep_exact_r2_stubfree/state.json`). Both converged at the first point, the Table II clock.

| Build | Clock (MHz) | WNS (ns) | SoC Fmax (MHz) | SoC LUT | FF | RAMB36 (ROM) |
|---|---|---|---|---|---|---|
| RV64IM_7SP_BRAM, stub-free | 58.000 | +0.134 | 58.454 | 9,190 | 4,384 | 18 (2) |
| RV64IM_7SP_BRAM, old R2 | 58.000 | +0.080 | 58.270 | 8,972 | 4,384 | 24 (8) |
| RV64IM_7SP_BRAM_Opt, stub-free | 80.952 | +0.020 | 81.084 | 8,234 | 3,910 | 18 (2) |
| RV64IM_7SP_BRAM_Opt, old R2 | 80.952 | +0.020 | 81.084 | 8,234 | 3,910 | 18 (2) |

- **BRAM:** the pair the reviewer cites (Dhrystone 24 → 18) is now 18 → 18. The data RAM is 16 RAMB36 in all four.
- **7SP_BRAM_Opt** never had the stub: identical to old R2 in every column.
- **7SP_BRAM SoC LUTs +218 (+2.4%)** come from synthesis, not implementation (post-synthesis 9,759 vs 9,218; both runs did a full resynthesis, incremental rejected). Per module: `instruction_memory` −32 (the 8-way BRAM output mux is gone), `alu` −324, `id_ex_register` +556, `ex_ex2_register` +180, top +134, `data_memory` +60. Timing-driven synthesis restructures across module boundaries once the ROM output arrives earlier; FFs are unchanged (4,384) and WNS improves. Not a functional change: the simulation RTL is byte-identical. The paper's LUT/FF/DSP counts are core-only and unchanged.
- **Cycles:** the images these builds read are byte-identical to old R2 (`dhrystone_RV64IM_58MHz.mem` b56a8cb7bb17, `dhrystone_RV64IM_80.952381MHz.mem` 29fa4efd5daf, 1,946 words), and the simulation RTL is identical, so the cycle counts are the old R2 ones.
- Verdict: the stub-free flow behaves as expected; proceed to the 32 SoC builds.
