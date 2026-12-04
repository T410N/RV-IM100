#!/usr/bin/env python3
"""Make trap return spec-compliant (N3, N11, N12) and squashed trap instructions inert (N13).

Origin of N3/N11/N12: the base core (5SP).  Every later variant inherits its
Trap_Controller, Hazard_Unit and Exception_Detector, so the fix is made at
5SP and carried down the lineage (lineage rule); N13 originates at 6SP.

N3   Trap_Controller forms the return address as {mepc[XLEN-1:2],2'b0} + 4.
     `mret` must jump to mepc.  The `+ 4` is removed; the built-in ROM handler
     (Instruction_Memory.v, data[7000..]) advances mepc itself instead: its
     `mret` word and the HINT NOPs behind it (padding for N11) are replaced by
     csrr x6, mepc / addi x6, x6, 4 / 5 NOPs (N5) / csrw mepc, x6 / mret.  No
     program image uses ROM words above 5826, so the 4-6 extra words are free.

N11  RETURN_MRET issues the redirect while the CSR file's ready handshake,
     which toggles every cycle while the FSM holds the mepc address, can be
     low.  pc_stall then discards the redirect, the stall is released, the
     instructions behind `mret` flow on, and only a second, unintended pass of
     the FSM (from the stale registered `trapped`) reaches mepc.  Fix:
       - RETURN_MRET fires only when csr_ready is high (it waits a cycle
         otherwise; the handshake guarantees the next cycle is ready);
       - the firing cycle (trap_done && trap_status == MRET) flushes IF/ID and
         ID/EX, as any other redirect does.

N13  (origin 6SP) An ecall/ebreak/mret/fence.i on the wrong path, already in
     EX when an older branch resolves a misprediction (EX2 and later), starts
     the trap FSM; trap_done = 0 then suppresses the redirect flush and pc_stall
     discards the redirect.  5SP resolves every redirect while such an
     instruction is still in ID, and its registered trap aborts after one
     cycle.  Fix (6SP onward): the exception detector masks an
     ecall/ebreak/mret/fence.i trap while a redirect is active; such a trap is
     registered only once its instruction is in EX or later, so the redirect
     comes from an older instruction.

N12  The FSM stalls every stage at once, so an older `csrw mepc` still in EX or
     MEM never reaches WB before `mret` reads mepc, and while the FSM owns the
     CSR port a CSR write sitting in WB is redirected to the trap address with
     trap data (it can zero mepc).  Fix: an `mret` in ID is held (IF/ID stall,
     ID/EX bubble) while any CSR write is in EX, MEM or WB.  A squashed `mret`
     (redirect in the same cycle) never holds.

Usage:
    scripts/fix_trap_return.py --dirs DIR [DIR ...]   # patch staged copies (experiments)
    scripts/fix_trap_return.py --dry-run [--list FILE]
    scripts/fix_trap_return.py
"""
import argparse
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "RV-IM100_RTL", "project_files"))
ROOTS = ["codes/RV32s", "codes/RV64s", "RV32s/SoCs", "RV32s/cores", "RV64s/SoCs", "RV64s/cores"]
EXCLUDE = ("/archive/", ".runs", ".cache", ".gen", "ackup")
MARK = "N12: hold mret in ID"          # idempotency marker (Hazard_Unit)


class Skip(Exception):
    pass


def once(t, old, new, what):
    n = t.count(old)
    if n != 1:
        raise ValueError("%s: expected 1 match, found %d" % (what, n))
    return t.replace(old, new)


# ---------------------------------------------------------------- Trap_Controller
RET_RE = re.compile(r"trap_target = \(\{csr_read_data\[([A-Za-z0-9_\-]+):2\], 2'b0\} \+ 4\);[^\n]*")


def patch_trap_controller(t, deep):
    if "input wire csr_ready" in t:
        raise Skip
    n = len(RET_RE.findall(t))
    if n != 2:
        raise ValueError("TrapController: %d return-address expressions" % n)
    t = RET_RE.sub(lambda m: "trap_target = {csr_read_data[%s:2], 2'b0};    // mret returns to mepc (N3)"
                   % m.group(1), t)
    m = re.search(r"\n([ \t]*)input wire \[XLEN-1:0\] csr_read_data,[^\n]*\n", t)
    if not m:
        raise ValueError("TrapController: csr_read_data port")
    t = t.replace(m.group(0), m.group(0) + m.group(1) + "input wire csr_ready,\n", 1)
    i = t.index("RETURN_MRET: begin")
    j = t.index("end", t.index("next_trap_handle_state", i))
    blk = t[i:j]
    m = re.search(r"\n([ \t]*)trap_done = 1'b1;\n[ \t]*next_trap_handle_state = IDLE;\n", blk)
    if not m:
        raise ValueError("TrapController: RETURN_MRET body")
    ind = m.group(1)
    new = ("\n%s// N11: redirect only in a cycle without a CSR-port stall; csr_ready toggles\n"
           "%s// while the FSM holds mepc, and a redirect under pc_stall is discarded.\n"
           "%sif (csr_ready) begin\n%s    trap_done = 1'b1;\n%s    next_trap_handle_state = IDLE;\n"
           "%send\n%selse begin\n%s    trap_done = 1'b0;\n%s    next_trap_handle_state = RETURN_MRET;\n"
           "%send\n") % ((ind,) * 10)
    return t[:i] + blk.replace(m.group(0), new) + t[j:]


# ---------------------------------------------------------------- Hazard_Unit
FLUSH_RE = re.compile(r"if \(trap_done && \((.+)\)\) begin")


def front_regs(t):
    """Pipeline registers from IF up to ID, and the register after ID.

    The trap FSM is entered from the ID-stage decode of mret, registered, so mret
    sits one stage past ID while the FSM runs; the instructions behind it are in
    the stages fed by these registers."""
    front = ["IF_IO", "IO_ID"] if "IO_ID_flush" in t else ["IF_ID"]
    after = "ID_EXR" if "ID_EXR_flush" in t else "ID_EX"
    for r in front + [after]:
        if not re.search(r"\b%s_flush\s*=\s*1'b0;" % r, t):
            raise ValueError("HazardUnit: no %s_flush" % r)
    return front, after


def patch_hazard(t, deep):
    if MARK in t:
        raise Skip
    front, after = front_regs(t)
    m = re.search(r"\n([ \t]*)input wire pth_done_flush,[^\n]*\n", t)
    if not m:
        raise ValueError("HazardUnit: pth_done_flush port")
    t = t.replace(m.group(0), m.group(0) + m.group(1) + "input wire mret_hold,\n"
                  + m.group(1) + "output wire trap_redirect,\n", 1)
    f = FLUSH_RE.findall(t)
    if len(f) != 1:
        raise ValueError("HazardUnit: %d redirect-flush conditions" % len(f))
    cond = f[0]
    m = re.search(r"\n([ \t]*)if \(trap_done && \(" + re.escape(cond) + r"\)\) begin\n", t)
    ind = m.group(1)
    t = t.replace(m.group(0), "\n%sif (trap_done && trap_redirect) begin\n" % ind, 1)
    # the redirect condition, exported for the exception detector (N12 hold, N13 mask)
    h = t.index(");", t.index("module HazardUnit"))
    t = t[:h + 2] + ("\n\n    // redirect by an older instruction (the condition of the redirect flush)\n"
                     "    assign trap_redirect = %s;\n" % cond) + t[h + 2:]
    # N11: the cycle in which RETURN_MRET fires squashes the instructions behind mret
    k = t.index("if (pth_done_flush")
    ls = t.rindex("\n", 0, k) + 1
    regs = "".join("%s    %s_flush = 1'b1;\n" % (ind, r) for r in front + [after])
    t = t[:ls] + ("%s// N11: the mret redirect squashes the instructions behind mret\n"
                  "%sif (trap_done && trap_status == `TRAP_MRET) begin\n%s%send\n\n"
                  % (ind, ind, regs, ind)) + t[ls:]
    # N12 hold: last in the combinational block, below every full stall
    k = t.rindex("endmodule")
    e = t.rindex("end", 0, k)
    stalls = "".join("%s    %s_stall = 1'b1;\n" % (ind, r) for r in front)
    hold = ("%s// %s until older CSR writes have completed (lowest priority)\n"
            "%sif (mret_hold && !%s_stall) begin\n%s%s    %s_flush = 1'b1;\n%send\n"
            % (ind, MARK, ind, front[-1], stalls, ind, after, ind))
    ls = t.rindex("\n", 0, e) + 1
    return t[:ls] + hold + t[ls:]


# ---------------------------------------------------------------- Exception_Detector
ENV_TRAPS = "(trap_status_q == `TRAP_MRET) || (trap_status_q == `TRAP_ECALL) || " \
            "(trap_status_q == `TRAP_EBREAK) || (trap_status_q == `TRAP_FENCEI)"


def patch_detector(t, deep):
    if "mret_hold" in t:
        raise Skip
    m = re.search(r"\n([ \t]*)input branch_estimation,[^\n]*\n", t)
    if not m:
        raise ValueError("ExceptionDetector: branch_estimation port")
    ind = m.group(1)
    t = t.replace(m.group(0), m.group(0) + "%sinput older_csr_write,\n%sinput redirect,\n%soutput wire mret_hold,\n"
                  % (ind, ind, ind), 1)
    m = re.search(r"\n([ \t]*)reg trapped_combinatorial;\n", t)
    if not m:
        raise ValueError("ExceptionDetector: trapped_combinatorial")
    ind = m.group(1)
    t = t.replace(m.group(0), m.group(0) + (
        "\n%s// N12: an mret in ID waits until no older CSR write (EX .. WB) is in flight.\n"
        "%s// A squashed mret (redirect in the same cycle) never holds.\n"
        "%swire ID_is_mret = (ID_opcode == `OPCODE_ENVIRONMENT) && (ID_funct3 == 3'b0) && (raw_imm == 12'h302);\n"
        "%sassign mret_hold = ID_is_mret && !redirect && older_csr_write;\n") % ((ind,) * 4), 1)
    m = re.search(r"\n([ \t]*)if \(MEM_trapped\) begin\n", t)
    if not m or t.count("if (MEM_trapped) begin") != 1:
        raise ValueError("ExceptionDetector: priority chain")
    ind = m.group(1)
    t = t.replace(m.group(0), "\n%sif (mret_hold) begin\n%s    ID_trapped = 1'b0;\n%s    ID_trap_status = `TRAP_NONE;\n%send\n"
                  % (ind, ind, ind, ind) + m.group(0), 1)
    if deep:
        t = mask_env_traps(t)
    return t


def mask_env_traps(t):
    """N13 (6SP onward): an ecall/ebreak/mret/fence.i trap is registered once its
    instruction is in EX or later; a redirect active in that cycle comes from an older
    instruction, so the trap belongs to a squashed instruction and is masked."""
    t = once(t, "output reg trapped,", "output wire trapped,", "ExceptionDetector: trapped port")
    m = re.search(r"output reg \[2:0\] trap_status", t)
    if not m:
        raise ValueError("ExceptionDetector: trap_status port")
    t = t.replace(m.group(0), "output wire [2:0] trap_status", 1)
    for a, b in (("trapped <= 1'b0;", "trapped_q <= 1'b0;"),
                 ("trap_status <= `TRAP_NONE;", "trap_status_q <= `TRAP_NONE;"),
                 ("trapped <= trapped_combinatorial;", "trapped_q <= trapped_combinatorial;"),
                 ("trap_status <= trap_status_combinatorial;", "trap_status_q <= trap_status_combinatorial;")):
        t = once(t, a, b, "ExceptionDetector: " + a)
    m = re.search(r"\n([ \t]*)reg trapped_combinatorial;\n", t)
    ind = m.group(1)
    t = t.replace(m.group(0), m.group(0) + (
        "%sreg trapped_q;\n%sreg [2:0] trap_status_q;\n"
        "%s// N13: a trap of a squashed ecall/ebreak/mret/fence.i is masked\n"
        "%swire squashed_env_trap = redirect && (%s);\n"
        "%sassign trapped = trapped_q && !squashed_env_trap;\n"
        "%sassign trap_status = squashed_env_trap ? `TRAP_NONE : trap_status_q;\n")
        % (ind, ind, ind, ind, ENV_TRAPS, ind, ind), 1)
    return t


# ---------------------------------------------------------------- core top
def instance(t, module):
    m = list(re.finditer(r"\b%s\s*(#\s*\([^;]*?\)\s*)?\w+\s*\(" % module, t))
    if len(m) != 1:
        return None, None
    i = m[0].start()
    return i, t.index(");", i)


def add_port(t, module, after_re, new_lines):
    i, j = instance(t, module)
    if i is None:
        raise ValueError("top: %s instance" % module)
    blk = t[i:j]
    m = re.search(r"\n([ \t]*)" + after_re + r"[^\n]*\n", blk)
    if not m:
        raise ValueError("top: %s anchor %s" % (module, after_re))
    add = "".join(m.group(1) + l + "\n" for l in new_lines)
    return t[:i] + blk.replace(m.group(0), m.group(0) + add, 1) + t[j:]


def patch_top(t, deep):
    if "TrapController" not in t or "ExceptionDetector" not in t or "HazardUnit" not in t:
        raise Skip
    if ".mret_hold(" in t:
        raise Skip
    stages = sorted(set(re.findall(r"\bwire\s+(EXR|EX2|EX|MEM|WB)_csr_write_enable\b", t)),
                    key=["EXR", "EX", "EX2", "MEM", "WB"].index)
    if stages[:1] not in (["EX"], ["EXR"]) or "WB" not in stages:
        raise ValueError("top: CSR write-enable stages %s" % stages)
    older = " || ".join("%s_csr_write_enable" % s for s in stages)
    t = add_port(t, "ExceptionDetector", r"\.branch_estimation\([^)]*\),",
                 [".older_csr_write(%s)," % older, ".redirect(trap_redirect),", ".mret_hold(mret_hold),"])
    t = add_port(t, "HazardUnit", r"\.pth_done_flush\([^)]*\),",
                 [".mret_hold(mret_hold),", ".trap_redirect(trap_redirect),"])
    t = add_port(t, "TrapController", r"\.csr_read_data\([^)]*\),", [".csr_ready(csr_ready),"])
    # declare the new nets before the first of the three instances that use them
    first = min(instance(t, mod)[0] for mod in ("ExceptionDetector", "HazardUnit", "TrapController"))
    ls = t.rindex("\n", 0, first) + 1
    return t[:ls] + "    wire mret_hold;        // N12\n    wire trap_redirect;    // N12/N13\n\n" + t[ls:]


# ---------------------------------------------------------------- built-in ROM trap handler
MRET_WORD = "{12'b001100000010, 5'b0, 3'b0, 5'b0, `OPCODE_ENVIRONMENT};"
HINT_WORD = "{12'h2BC, 5'd0, `ITYPE_ADDI, 5'd0, `OPCODE_ITYPE};"
RETURN_SEQ = [   # every path of the handler ends at the mret word; it now advances mepc first
    ("{12'h341, 5'd0, 3'b010, 5'd6, `OPCODE_ENVIRONMENT};", "csrrs x6, mepc, x0:  x6 = mepc (N3: mret returns to mepc)"),
    ("{12'd4, 5'd6, `ITYPE_ADDI, 5'd6, `OPCODE_ITYPE};", "addi x6, x6, 4:      resume after the trapping instruction"),
] + [("{12'd0, 5'd0, `ITYPE_ADDI, 5'd0, `OPCODE_ITYPE};", "nop:                 x6 -> csrw spacing (N5)")] * 5 + [
    ("{12'h341, 5'd6, 3'b001, 5'd0, `OPCODE_ENVIRONMENT};", "csrrw x0, mepc, x6:  mepc = x6"),
    (MRET_WORD, "MRET:                PC = mepc"),
]


def patch_rom_handler(t, deep):
    if "N3: mret returns to mepc" in t:
        raise Skip
    m = re.search(r"\n([ \t]*)data\[(\d+)\] = " + re.escape(MRET_WORD) + r"[^\n]*\n", t)
    if not m or t.count(MRET_WORD) != 1:
        raise ValueError("ROM handler: mret word")
    ind, n = m.group(1), int(m.group(2))
    s, e = m.start() + 1, m.end()
    k = n + 1
    while True:      # the HINT tail behind mret (and blank/comment lines between)
        h = re.match(r"(?:[ \t]*(?://[^\n]*)?\n)*[ \t]*data\[%d\] = %s[^\n]*\n" % (k, re.escape(HINT_WORD)), t[e:])
        if not h:
            break
        e += h.end()
        k += 1
    if k == n + 1:
        raise ValueError("ROM handler: no HINT tail after mret")
    used = {int(x) for x in re.findall(r"data\[(\d+)\] =", t[:s] + t[e:])}
    clash = used & set(range(n, n + len(RETURN_SEQ)))
    if clash:
        raise ValueError("ROM handler: words %s already used" % sorted(clash))
    new = "".join("%sdata[%d] = %s\t\t// %s\n" % (ind, n + i, w, c) for i, (w, c) in enumerate(RETURN_SEQ))
    return t[:s] + new + t[e:]


PATCHES = {"Trap_Controller.v": patch_trap_controller, "Hazard_Unit.v": patch_hazard,
           "Exception_Detector.v": patch_detector, "Instruction_Memory.v": patch_rom_handler}


VARIANT_RE = re.compile(r"RV(32|64)IM?_?(\d)SP")


def is_deep(p, base):
    """6SP onward (N13 originates at 6SP); the variant is read from the project directory."""
    rel = os.path.relpath(p, base)
    m = VARIANT_RE.search(rel.split(os.sep)[0] if base != REPO else rel.split(os.sep)[2])
    if not m:
        raise ValueError("cannot tell the variant of %s" % p)
    return m.group(2) != "5"


def patch_file(p, dry, base):
    f = os.path.basename(p)
    t = open(p, newline="", errors="replace").read()
    fn = PATCHES.get(f)
    if fn is None:
        if "TrapController" not in t:
            return None
        fn = patch_top
    if fn is patch_rom_handler and "OPCODE_ENVIRONMENT};" not in t:
        return None      # memory without a built-in handler (staged copies, BRAM wrappers)
    out = fn(t, is_deep(p, base))
    if not dry:
        open(p, "w", newline="").write(out)
    return fn.__name__


def walk(dirs):
    for d in dirs:
        base = REPO if d.startswith(REPO) else os.path.dirname(os.path.dirname(os.path.abspath(d)))
        for dp, _ds, fs in os.walk(d):
            if any(x in dp for x in EXCLUDE):
                continue
            for f in sorted(fs):
                if f.endswith(".v") and f != "sim_top.v" and not f.endswith("_SoC_TOP.v"):
                    yield os.path.join(dp, f), base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dirs", nargs="+", help="patch these directories instead of the repository copies")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list")
    args = ap.parse_args()
    dirs = args.dirs or [os.path.join(REPO, r) for r in ROOTS]
    done, errors, paths = 0, [], []
    for p, base in walk(dirs):
        try:
            what = patch_file(p, args.dry_run, base)
        except Skip:
            continue
        except ValueError as e:
            errors.append("%s: %s" % (p, e))
            continue
        if what:
            done += 1
            paths.append(p)
            print("%-100s %s" % (os.path.relpath(p, REPO) if not args.dirs else p, what))
    if args.list:
        open(args.list, "w").write("\n".join(sorted(paths)) + "\n")
    print("\n%s %d files, %d errors" % ("would patch" if args.dry_run else "patched", done, len(errors)))
    for e in errors:
        print("!! " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
