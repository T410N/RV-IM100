#!/bin/bash
# Functional battery after the D2 redesign and the trap-return revert (all 16 socs_* simulators).
# trap_ret and ma_trap run with R1 trap-return semantics (mret to mepc + 4): informative.
cd "$(dirname "$0")/../../.."
L=logs/r2_timing/fixed
S32="socs_RV32I_5SP socs_RV32IM_5SP socs_RV32IM_6SP socs_RV32IM_7SP socs_RV32IM_7SP_BRAM socs_RV32IM_7SP_BRAM_Opt socs_RV32IM_8SP socs_RV32IM_8SP_withoutOpt"
S64="socs_RV64I_5SP socs_RV64IM_5SP socs_RV64IM_6SP socs_RV64IM_7SP socs_RV64IM_7SP_BRAM socs_RV64IM_7SP_BRAM_Opt socs_RV64IM_8SP socs_RV64IM_8SP_withoutOpt"
D32="socs_RV32IM_6SP socs_RV32IM_7SP socs_RV32IM_7SP_BRAM socs_RV32IM_7SP_BRAM_Opt socs_RV32IM_8SP socs_RV32IM_8SP_withoutOpt"
D64="socs_RV64IM_6SP socs_RV64IM_7SP socs_RV64IM_7SP_BRAM socs_RV64IM_7SP_BRAM_Opt socs_RV64IM_8SP socs_RV64IM_8SP_withoutOpt"
python3 directed/trap_ret.py --xlen 32 --csv $L/trap_ret_rv32.csv $S32 > $L/trap_ret_rv32.log 2>&1
python3 directed/trap_ret.py --xlen 64 --csv $L/trap_ret_rv64.csv $S64 > $L/trap_ret_rv64.log 2>&1
python3 directed/csr_ret.py --xlen 32 --csv $L/csr_ret_rv32.csv $S32 > $L/csr_ret_rv32.log 2>&1
python3 directed/csr_ret.py --xlen 64 --csv $L/csr_ret_rv64.csv $S64 > $L/csr_ret_rv64.log 2>&1
python3 directed/mext_branch.py --xlen 32 $D32 > $L/mext_branch_rv32.log 2>&1
python3 directed/mext_branch.py --xlen 64 $D64 > $L/mext_branch_rv64.log 2>&1
python3 directed/rom_load.py --xlen 32 $D32 > $L/rom_load_rv32.log 2>&1
python3 directed/rom_load.py --xlen 64 $D64 > $L/rom_load_rv64.log 2>&1
python3 directed/csr_ids.py --xlen 32 $S32 > $L/csr_ids_rv32.log 2>&1
python3 directed/csr_ids.py --xlen 64 $S64 > $L/csr_ids_rv64.log 2>&1
python3 -I directed/ma_trap.py --r1-mret > $L/ma_trap.log 2>&1
python3 directed/aapg_vs_ref.py --pool rv32i socs_RV32I_5SP > $L/aapg_rv32i.log 2>&1
python3 directed/aapg_vs_ref.py --pool rv64i socs_RV64I_5SP > $L/aapg_rv64i.log 2>&1
python3 directed/aapg_vs_ref.py --pool rv32im $D32 > $L/aapg_rv32im.log 2>&1
python3 directed/aapg_vs_ref.py --pool rv64im $D64 > $L/aapg_rv64im.log 2>&1
RVIM_SOURCE=socs python3 scripts/run.py > $L/riscof.log 2>&1
cp results_socs.csv $L/results_socs.csv
RVIM_SOURCE=socs python3 scripts/run_rvtests.py > $L/rvtests.log 2>&1
cp logs/rvtests_results.csv $L/rvtests_results.csv
RVIM_SOURCE=socs python3 logs/r2_ma_disclose/run_ma.py /tmp/rv-im100/ma_tm > $L/ma_data_ma_addr.log 2>&1
python3 directed/csr_hazard.py --xlen 32 --csv $L/csr_hazard_rv32.csv $S32 > $L/csr_hazard_rv32.log 2>&1
python3 directed/csr_hazard.py --xlen 64 --csv $L/csr_hazard_rv64.csv $S64 > $L/csr_hazard_rv64.log 2>&1
echo DONE
