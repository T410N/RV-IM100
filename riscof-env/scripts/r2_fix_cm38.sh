#!/usr/bin/env bash
# R2: RV64IM_5SP CoreMark was built with the 45 MHz image under the 38 MHz name (a race between
# concurrent sweep workers in build_image_exact.sh, fixed there).  Install the correct image,
# re-implement at 38 MHz, write the bitstream, and re-capture power (saif_v3, fresh netlist).
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
source /tools/Xilinx/2025.2/Vivado/settings64.sh
K=RV64IM_5SP_coremark; P="$R/RV-IM100_RTL/project_files/.sweep/r2/$K"; GOOD="$R/benchmarks/coremarks/coremark_RV64IM_38MHz.mem"
[ "$(md5sum < "$GOOD" | cut -c1-32)" = cfb708ca3dd63eadd6e61a46cbcfa7df ] || { echo "!! image not the 38 MHz build"; exit 1; }
IMG="$P/RV64IM72F_5SP_FPGA.srcs/sources_1/imports/RV64IM72F_5SP/coremark_RV64IM_38MHz.mem"
cp "$GOOD" "$IMG"
BIT="$R/bitstream/r2/RV64IM_5SP_coremark_38MHz.bit"
[ -s "$BIT" ] && [ ! -e "$BIT.wrong-image" ] && mv "$BIT" "$BIT.wrong-image"
rm -f "$P"/*.lock; L="$E/logs/r2_fix_cm38"; mkdir -p "$L"
echo ">>> reimpl $(date +%H:%M)"
vivado -mode batch -nojournal -nolog -notrace -source "$E/scripts/bitstream_impl.tcl" \
  -tclargs "$(ls "$P"/*.xpr)" 38 "$IMG" "$BIT" reimpl > "$L/reimpl.log" 2>&1
grep -m1 '^CLOCK name=clk_out1' "$L/reimpl.log"; [ -s "$BIT" ] || { echo "!! no bitstream"; exit 1; }
echo ">>> SAIF $(date +%H:%M)"
W="$E/saif_r3/$K"; [ -d "$W" ] && mv "$W" "$E/saif_r3/.${K}.wrong-image"
mkdir -p "$W"
vivado -mode batch -nojournal -nolog -notrace -source "$E/scripts/saif_netlist.tcl" \
  -tclargs "$(ls "$P"/*.xpr)" "$W" > "$W/netlist.log" 2>&1
sed -i '/\$sdf_annotate/d' "$W/netlist.v"; rm -f "$W/netlist.sdf"
XREL=$(realpath --relative-to="$R/RV-IM100_RTL/project_files" "$(ls "$P"/*.xpr)")
SAIF_DIR=saif_r3 bash "$E/scripts/saif_v3.sh" RV64IM_5SP coremark "$XREL" > "$L/saif.log" 2>&1; tail -2 "$L/saif.log"
echo "=== done $(date +%H:%M)"
