# Micro-kernel simulation results

1814/1814 runs passed functional and counter checks.

Cycles and CPI refer only to the retirement-bounded region. Occupancy buckets are not additive CPI penalties.

| Variant | Runs | Pass | Independent ALU CPI | RAW gap 0 CPI | Load gap 0 CPI |
|---|---:|---:|---:|---:|---:|
| socs_RV32IM_5SP | 104 | 104 | 1.0000 | 1.0000 | 1.0000 |
| socs_RV32IM_6SP | 104 | 104 | 1.0001 | 1.0001 | 1.1231 |
| socs_RV32IM_7SP | 104 | 104 | 1.0154 | 1.0154 | 1.1385 |
| socs_RV32IM_7SP_BRAM | 104 | 104 | 1.0154 | 1.0154 | 1.1385 |
| socs_RV32IM_7SP_BRAM_Opt | 104 | 104 | 1.0154 | 1.0154 | 1.1385 |
| socs_RV32IM_8SP | 104 | 104 | 1.0232 | 1.1462 | 1.2693 |
| socs_RV32IM_8SP_withoutOpt | 104 | 104 | 1.0232 | 1.1462 | 1.2693 |
| socs_RV32I_5SP | 83 | 83 | 1.0000 | 1.0000 | 1.0000 |
| socs_RV64IM_5SP | 130 | 130 | 1.0000 | 1.0000 | 1.0000 |
| socs_RV64IM_6SP | 130 | 130 | 1.0001 | 1.0001 | 1.1231 |
| socs_RV64IM_7SP | 130 | 130 | 1.0154 | 1.0154 | 1.1385 |
| socs_RV64IM_7SP_BRAM | 130 | 130 | 1.0154 | 1.0154 | 1.1385 |
| socs_RV64IM_7SP_BRAM_Opt | 130 | 130 | 1.0154 | 1.0154 | 1.1385 |
| socs_RV64IM_8SP | 130 | 130 | 1.0232 | 1.1462 | 1.2693 |
| socs_RV64IM_8SP_withoutOpt | 130 | 130 | 1.0232 | 1.1462 | 1.2693 |
| socs_RV64I_5SP | 93 | 93 | 1.0000 | 1.0000 | 1.0000 |

## Failed runs

None.
