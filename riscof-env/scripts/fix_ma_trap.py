#!/usr/bin/env python3
"""Make RV64 misaligned LD, LWU and SD trap like every other misaligned access.

Defect (all 8 RV64 variants, every project copy): ExceptionDetector checks
LH/LHU/LW and SH/SW only, and the core tops hand it alu_result[1:0], so

  * misaligned LD and LWU do not trap; the low address bits are dropped and the
    aligned doubleword or word is returned;
  * misaligned SD does not trap either; the write is silently dropped.

The privileged spec requires mcause 4 / 6 with no architectural effect, which is
what the cores already do for LW and SW.  The fix is the same check, extended:

  ExceptionDetector (RV64 copies only), in the same stages that already check
  LW/SW on that design:
    - EX2_alu_result and MEM_alu_result ports widen from [1:0] to [2:0]
    - the `LOAD_LW case also covers `LOAD_LWU
    - the load case gains `LOAD_LD : trap if addr[2:0] != 0
    - the store case gains `STORE_SD: trap if addr[2:0] != 0
    - JAL/JALR target checks compare [1:0] explicitly, so they are unchanged
  Which stage must raise the trap depends on the design.  The RTL-optimized
  cores (7SP_BRAM_Opt, 8SP) defer exception detection from EX to BR (Table I,
  "Exc.Det. (EX->BR)") and suppress a trapping instruction precisely from
  EX2/MEM; on them the EX-stage check, which reads the ALU output
  combinationally, is left exactly as it was, because extending it moved the
  RV64IM_8SP core-only critical path onto EX_funct3 -> ALU -> alu_result ->
  trap_status (100.664 -> 96.043 MHz).  Every other core relies on its EX-stage
  check: a trap raised only from EX2/MEM there still lets the load write rd
  (6SP, 7SP, 7SP_BRAM, 8SP_withoutOpt) or is ignored (5SP), so those cores get
  the new cases in EX as well, exactly like their existing LW/SW check.
  directed/ma_trap.py verifies both: the trap is taken and rd / memory are
  left untouched.
  Core tops (RV64 copies only)
    - the EX2/MEM connections pass [2:0] instead of [1:0]

The edit is textual and anchored on patterns every copy shares, and each file's
match counts are asserted, so a copy that does not look as expected is reported
rather than half-patched.  Idempotent: a patched file is detected and skipped.

Usage:
    scripts/fix_ma_trap.py --dry-run
    scripts/fix_ma_trap.py
"""
import argparse
import hashlib
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "RV-IM100_RTL", "project_files"))
ROOTS = ["codes/RV64s", "RV64s/SoCs", "RV64s/cores"]
EXCLUDE = ("/archive/", ".runs", ".cache", ".gen", "ackup")
MARK = "`LOAD_LW, `LOAD_LWU"

# A complete LW case: label, 2-bit compare, trap/no-trap assignments.
LW_CASE = re.compile(
    r"(?P<ind>[ \t]*)`LOAD_LW: begin\n"
    r"(?P<body>[ \t]*if \((?P<sig>\w+)\[1:0\] != 2'b00\) begin\n"
    r"[ \t]*(?P<p>\w+)_trapped = 1'b1;\n"
    r"[ \t]*(?P=p)_trap_status = `TRAP_MISALIGNED_LOAD;\n"
    r"[ \t]*end ?\n"
    r"[ \t]*else begin\n"
    r"[ \t]*(?P=p)_trapped = 1'b0;\n"
    r"[ \t]*(?P=p)_trap_status = `TRAP_NONE;\n"
    r"[ \t]*end\n"
    r"[ \t]*end\n)")
SW_CASE = re.compile(
    r"(?P<ind>[ \t]*)`STORE_SW: begin\n"
    r"(?P<body>[ \t]*if \((?P<sig>\w+)\[1:0\] != 2'b00\) begin\n"
    r"[ \t]*(?P<p>\w+)_trapped = 1'b1;\n"
    r"[ \t]*(?P=p)_trap_status = `TRAP_MISALIGNED_STORE;\n"
    r"[ \t]*end ?\n"
    r"[ \t]*else begin\n"
    r"[ \t]*(?P=p)_trapped = 1'b0;\n"
    r"[ \t]*(?P=p)_trap_status = `TRAP_NONE;\n"
    r"[ \t]*end\n"
    r"[ \t]*end\n)")
JUMP_CMP = re.compile(r"if \((\w*alu_result) == 2'b0\)")
PORT = re.compile(r"input \[1:0\] (\w*alu_result),")
CONN = re.compile(r"\.(\w*alu_result)\(\1\[1:0\]\)")


EX_SIG = "alu_result"     # the combinational EX-stage address
EX_LSB = "EX_addr_lsb"    # base cores: low 3 address bits computed beside the ALU
OPT = re.compile(r"_(7SP_BRAM_Opt|8SP)(_|$)")


def is_opt(path):
    """RTL-optimized cores: EX-stage check left untouched (see module docstring).

    Decided by the project directory (codes/RV64s/<p>, RV64s/SoCs/<p>,
    RV64s/cores/<p>): deeper directory names are Vivado leftovers and can name
    a different variant (an 8SP_withoutOpt project keeps an ..._8SP_100MHz dir).
    """
    project = os.path.relpath(path, REPO).split(os.sep)[2]
    return bool(OPT.search(project)) and "withoutOpt" not in project


def arm(m, label, sig, width):
    """A copy of the matched LW/SW arm for `label`, checking `sig` over `width` bits."""
    cmp_old = "%s[1:0] != 2'b00" % m.group("sig")
    cmp_new = ("%s[2:0] != 3'b000" if width == 3 else "%s[1:0] != 2'b00") % sig
    return "%s%s: begin\n%s" % (m.group("ind"), label, m.group("body").replace(cmp_old, cmp_new))


def patch_detector(src, opt):
    """Late stages (EX2/MEM): LW also covers LWU, plus LD and SD arms on the
    registered address.  EX stage: untouched on the optimized cores; on the
    base cores, separate LWU/LD/SD arms on EX_addr_lsb, a 3-bit address
    computed beside the ALU, so the existing LW/SW arms and the ALU-output
    path stay exactly as they were."""
    if MARK in src:
        return None, "already patched"
    n_lw = len(LW_CASE.findall(src))
    n_sw = len(SW_CASE.findall(src))
    n_lw_label = src.count("`LOAD_LW: begin")
    n_sw_label = src.count("`STORE_SW: begin")
    if n_lw != n_lw_label or n_sw != n_sw_label or n_lw == 0:
        raise ValueError("LW %d/%d, SW %d/%d cases matched" % (n_lw, n_lw_label, n_sw, n_sw_label))
    cnt = {"late": 0, "ex": 0}

    def lw(m):
        if m.group("sig") == EX_SIG:
            if opt:
                return m.group(0)
            cnt["ex"] += 1
            return (m.group(0) + arm(m, "`LOAD_LWU", EX_LSB, 2)
                    + arm(m, "`LOAD_LD", EX_LSB, 3))
        cnt["late"] += 1
        return (m.group(0).replace("`LOAD_LW: begin", MARK + ": begin", 1)
                + arm(m, "`LOAD_LD", m.group("sig"), 3))

    def sw(m):
        if m.group("sig") == EX_SIG:
            if opt:
                return m.group(0)
            cnt["ex"] += 1
            return m.group(0) + arm(m, "`STORE_SD", EX_LSB, 3)
        cnt["late"] += 1
        return m.group(0) + arm(m, "`STORE_SD", m.group("sig"), 3)

    out = LW_CASE.sub(lw, src)
    out = SW_CASE.sub(sw, out)
    late = lambda name: name != EX_SIG  # noqa: E731
    out = JUMP_CMP.sub(lambda m: "if (%s[1:0] == 2'b0)" % m.group(1)
                       if late(m.group(1)) else m.group(0), out)
    out = PORT.sub(lambda m: "input [2:0] %s," % m.group(1) if late(m.group(1)) else m.group(0), out)
    n_p = sum(late(m.group(1)) for m in PORT.finditer(src))
    if n_p not in (1, 2):
        raise ValueError("%d late alu_result ports widened" % n_p)
    if not opt:
        out, k = re.subn(r"(\n([ \t]*)input \[1:0\] alu_result,\n)",
                         r"\1\2input [2:0] %s,\n" % EX_LSB, out, count=1)
        if k != 1 or cnt["ex"] == 0:
            raise ValueError("base core without an EX-stage check")
    return out, "late arms %d, EX arms %d, late ports %d" % (cnt["late"], cnt["ex"], n_p)


def patch_top(src, opt):
    i = src.find("ExceptionDetector ")
    j = src.find(");", i)
    block = src[i:j]
    if "alu_result[2:0])" in block:
        return None, "already patched"
    new = CONN.sub(lambda m: ".%s(%s[2:0])" % (m.group(1), m.group(1))
                   if m.group(1) != EX_SIG else m.group(0), block)
    n = sum(m.group(1) != EX_SIG for m in CONN.finditer(block))
    if n not in (1, 2):
        raise ValueError("%d late connections rewritten" % n)
    note = "late connections %d" % n
    if not opt:
        # The operand the ALU adds the immediate to: src_A on the 5/6/7-stage
        # tops, the EXR/EX-registered EX_src_A on 8SP_withoutOpt.
        op = "src_A" if re.search(r"reg\s+\[XLEN-1:0\]\s+src_A;", src) else "EX_src_A"
        if not re.search(r"\b%s\b" % op, src) or not re.search(r"\bEX_imm\b", src):
            raise ValueError("no %s / EX_imm for the address LSBs" % op)
        new, k = re.subn(r"(\n([ \t]*)\.alu_result\(alu_result\[1:0\]\),)",
                         r"\n\2.%s(%s),\1" % (EX_LSB, EX_LSB), new, count=1)
        if k != 1:
            raise ValueError("EX alu_result connection not found")
        decl = ("    // Misaligned-access check for LD/LWU/SD: the low address bits are\n"
                "    // computed beside the ALU so the check stays off the ALU-output path.\n"
                "    wire [2:0] %s = %s[2:0] + EX_imm[2:0];\n\n" % (EX_LSB, op))
        line = src.rfind("\n", 0, i) + 1
        return src[:line] + decl + src[line:i] + new + src[j:], note + ", EX lsb from " + op
    return src[:i] + new + src[j:], note


def files():
    for root in ROOTS:
        for dp, _ds, fs in os.walk(os.path.join(REPO, root)):
            if any(x in dp for x in EXCLUDE):
                continue
            for f in fs:
                if not f.endswith(".v"):
                    continue
                p = os.path.join(dp, f)
                if f == "Exception_Detector.v":
                    yield p, patch_detector
                else:
                    with open(p, errors="ignore") as fh:
                        if "ExceptionDetector " in fh.read():
                            yield p, patch_top


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    done = skipped = 0
    errors = []
    before, after = {}, {}
    for p, fn in sorted(files()):
        with open(p, newline="") as fh:
            src = fh.read()
        crlf = "\r\n" in src
        text = src.replace("\r\n", "\n")
        try:
            out, note = fn(text, is_opt(p))
            note = ("opt   " if is_opt(p) else "base  ") + note
        except ValueError as e:
            errors.append("%s: %s" % (os.path.relpath(p, REPO), e))
            continue
        if fn is patch_detector:
            before.setdefault(hashlib.md5(text.encode()).hexdigest(), []).append(p)
        if out is None:
            skipped += 1
            continue
        if fn is patch_detector:
            after.setdefault(hashlib.md5(text.encode()).hexdigest(), set()).add(
                hashlib.md5(out.encode()).hexdigest())
        done += 1
        print("%-110s %s" % (os.path.relpath(p, REPO), note))
        if not args.dry_run:
            with open(p, "w", newline="") as fh:
                fh.write(out.replace("\n", "\r\n") if crlf else out)
    print("\n%s %d files, %d already patched, %d errors"
          % ("would patch" if args.dry_run else "patched", done, skipped, len(errors)))
    # Copies that were identical before must stay identical after.
    for h, outs in after.items():
        if len(outs) != 1:
            errors.append("detector version %s diverged into %d results" % (h[:8], len(outs)))
    print("detector versions: %d before -> %d after"
          % (len(after), len({o for s in after.values() for o in s})))
    for e in errors:
        print("!! " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
