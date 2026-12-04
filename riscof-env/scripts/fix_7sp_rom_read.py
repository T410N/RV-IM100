#!/usr/bin/env python3
"""Hold the ROM data read of a load that is stalled in MEM (D4, and N8 on RV32).

On the 7-stage cores the ROM data port of InstructionMemory is a registered
read addressed by EX2_alu_result, so a load's ROM data arrives when it reaches
MEM.  Two stall-hold mechanisms exist in the lineage, and the widths combine
them differently:

  variant           read gate (read_stall=EX_MEM_stall)  hold (rom_read_data_safe)  directed/rom_load.py (R1)
  RV64IM_7SP        no                                    no                         fails 174/928   <- D4
  RV32IM_7SP        no                                    yes                        passes
  RV64IM_7SP_BRAM   yes                                   no                         passes
  RV32IM_7SP_BRAM   yes                                   yes                        fails 156/832   <- N8
  later variants    yes                                   no                         pass

Without either, a ROM load held in MEM by a stall (an M-op or a CSR access in
EX) picks up, on the next edge, the ROM read of the instruction now in EX2; on
RV64IM_7SP this is the qrduino `lbu` that returns 0.  With both, the two holds
interfere.  The fix aligns each failing variant with RV64IM_7SP_BRAM and every
later variant (read gate, no hold):

  RV64IM_7SP       InstructionMemory gains `input read_stall` and its ROM read
                   is gated `if (clk_enable && !read_stall)`; the core top
                   connects `.read_stall(EX_MEM_stall)`.  (The cores/ copy keeps
                   its memories outside the core, so only the module changes.)
  RV32IM_7SP_BRAM  DataMemory takes `.rom_read_data(rom_read_data)` instead of
                   the held `rom_read_data_safe` (the hold logic is left in
                   place unused; synthesis removes it).

RV32IM_7SP (hold only) passed, and was first left alone.  It is now aligned
with RV64IM_7SP as well (lineage rule + Design Rule 3: both widths introduce
the same mechanism at 7SP and inherit it):

  RV32IM_7SP       InstructionMemory gains the same `read_stall` gate, and its
                   ROM register is written non-blocking (`<=`; the R1 copy used
                   a blocking `=` inside the clocked block, the only clocked
                   copy in the lineage that does); the top connects
                   `.read_stall(EX_MEM_stall)` and DataMemory takes
                   `rom_read_data` instead of the held `rom_read_data_safe`.

Usage:
    scripts/fix_7sp_rom_read.py --dry-run [--list FILE]
    scripts/fix_7sp_rom_read.py
"""
import argparse
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "RV-IM100_RTL", "project_files"))
ROOTS = ["codes/RV32s", "codes/RV64s", "RV32s/SoCs", "RV32s/cores", "RV64s/SoCs", "RV64s/cores"]
EXCLUDE = ("/archive/", ".runs", ".cache", ".gen", "ackup")


def project(rel):
    return rel.split(os.sep)[2]


def is_rv64_7sp(rel):
    p = project(rel)
    return p.startswith("RV64IM_7SP") and "BRAM" not in p


def is_rv32_7sp(rel):
    p = project(rel)
    return p.startswith("RV32IM_7SP") and "BRAM" not in p


def patch_imem32(src):
    """RV32IM_7SP: the RV64 form of the ROM read (gate, non-blocking)."""
    out = patch_imem(src)
    if out is None:
        return None
    blocking = "rom_read_data = data[rom_address[15:2]];"
    if out.count(blocking) != 1:
        raise ValueError("blocking ROM assignment not found once")
    return out.replace(blocking, "rom_read_data <= data[rom_address[15:2]];")


def patch_top32_7sp(src):
    out = patch_top64(src)                 # connect .read_stall(EX_MEM_stall)
    if out is None:
        return None
    out2 = patch_top32(out)                # drop the held ROM data
    if out2 is None:
        raise ValueError("rom_read_data_safe not connected")
    return out2


def is_rv32_7sp_bram(rel):
    p = project(rel)
    return p.startswith("RV32IM_7SP_BRAM") and "Opt" not in p


def patch_imem(src):
    if "input read_stall" in src:
        return None
    if src.count("\tinput pc_stall,\n") != 1:
        raise ValueError("pc_stall port not found once")
    out = src.replace("\tinput pc_stall,\n", "\tinput pc_stall,\n\tinput read_stall,\n")
    k = out.index("rom_read_data <=")
    i = out.rindex("if (clk_enable) begin", 0, k)
    if out[i:k].count("always") or "rom_access" not in out[i:k]:
        raise ValueError("ROM read block not where expected")
    return out[:i] + "if (clk_enable && !read_stall) begin" + out[i + len("if (clk_enable) begin"):]


def patch_top64(src):
    i = src.find("InstructionMemory instruction_memory")
    if i < 0:
        return None                      # cores/ top: memories are external
    j = src.index(");", i)
    blk = src[i:j]
    if ".read_stall(" in blk:
        return None
    if blk.count(".pc_stall(pc_stall),") != 1 or "EX_MEM_stall" not in src:
        raise ValueError("instruction_memory instance not as expected")
    return src[:i] + blk.replace(".pc_stall(pc_stall),",
                                 ".pc_stall(pc_stall),\n        .read_stall(EX_MEM_stall),") + src[j:]


def patch_top32(src):
    if ".rom_read_data(rom_read_data_safe)," not in src:
        return None
    if src.count(".rom_read_data(rom_read_data_safe),") != 1:
        raise ValueError("rom_read_data_safe connected more than once")
    return src.replace(".rom_read_data(rom_read_data_safe),", ".rom_read_data(rom_read_data),")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list")
    args = ap.parse_args()
    done, errors, paths = 0, [], []
    for root in ROOTS:
        for dp, _ds, fs in os.walk(os.path.join(REPO, root)):
            if any(x in dp for x in EXCLUDE):
                continue
            for f in fs:
                if not f.endswith(".v"):
                    continue
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, REPO)
                if is_rv64_7sp(rel) and f == "Instruction_Memory.v":
                    fn, what = patch_imem, "read_stall gate"
                elif is_rv64_7sp(rel) and f != "Instruction_Memory.v":
                    fn, what = patch_top64, "connect read_stall"
                elif is_rv32_7sp(rel) and f == "Instruction_Memory.v":
                    fn, what = patch_imem32, "read_stall gate (RV32 align)"
                elif is_rv32_7sp(rel) and f != "Instruction_Memory.v":
                    fn, what = patch_top32_7sp, "connect read_stall, drop hold (RV32 align)"
                elif is_rv32_7sp_bram(rel):
                    fn, what = patch_top32, "drop held ROM data"
                else:
                    continue
                src = open(p, newline="").read()
                try:
                    out = fn(src)
                except ValueError as e:
                    errors.append("%s: %s" % (rel, e))
                    continue
                if out is None:
                    continue
                done += 1
                paths.append(rel)
                print("%-110s %s" % (rel, what))
                if not args.dry_run:
                    open(p, "w", newline="").write(out)
    if args.list:
        open(args.list, "w").write("\n".join(sorted(paths)) + "\n")
    print("\n%s %d files, %d errors" % ("would patch" if args.dry_run else "patched", done, len(errors)))
    for e in errors:
        print("!! " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
