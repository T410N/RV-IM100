#!/usr/bin/env python3
"""Directed test: the built-in ROM trap handler of each variant, end to end (N3).

Every Instruction_Memory.v of the SoC builds overwrites ROM words 7000.. with a
hand-assembled trap handler (byte address 0x6D60, the reset value of mtvec).
The simulators load programs through +HEX instead, so the handler is not part
of any other test.  This test evaluates the handler words exactly as written in
a given Instruction_Memory.v, places them at word 7000 behind a small program
that leaves mtvec at its reset value, and checks that the handler returns to
the instruction after the trapping one.

Program:  s4 = 0;  ecall;  s4 += 1;  s4 += 16;  lh (misaligned);  s4 += 256;
          s4 += 4096;  store s4, x1, x30;  halt.
A correct return (R1: hardware `+ 4` with the original handler; fixed: spec
`mret` with the handler advancing mepc) executes every marker once: the ecall
part gives s4[7:0] = 0x11, the misaligned-LH part s4[15:8] = 0x11.  (The
handler's own ecall branch, `beq x6, x7, +26`, targets a halfword address and
falls into its misaligned path; that is a property of the original handler,
not of the return, so x1 is reported but not graded.)  The misaligned LH part is reported
separately: misaligned trap entry is best effort (D5/N4; 8SP and 8SP_withoutOpt
lose an LH trap).

Usage:
    directed/rom_handler.py --xlen 32|64 SIM=INSTRUCTION_MEMORY.v [...]
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREFIX = "riscv64-unknown-elf-"
SIG = 0x10000100
SCRATCH = 0x10007000
HANDLER_WORD = 7000
MACROS = {"OPCODE_ENVIRONMENT": (7, 0b1110011), "OPCODE_ITYPE": (7, 0b0010011),
          "OPCODE_BRANCH": (7, 0b1100011), "OPCODE_JAL": (7, 0b1101111),
          "ITYPE_ADDI": (3, 0), "BRANCH_BEQ": (3, 0)}


def field(tok):
    tok = tok.strip()
    if tok.startswith("`"):
        return MACROS[tok[1:]]
    m = re.fullmatch(r"(\d+)'([bdh])([0-9a-fA-F_]+)", tok)
    if not m:
        raise ValueError("cannot evaluate %r" % tok)
    w, base, v = int(m.group(1)), m.group(2), m.group(3).replace("_", "")
    return w, int(v, {"b": 2, "d": 10, "h": 16}[base])


def handler_words(path):
    words = {}
    for m in re.finditer(r"data\[(\d+)\]\s*=\s*\{([^}]*)\};", open(path, errors="replace").read()):
        n = int(m.group(1))
        if n < HANDLER_WORD:
            continue
        val, width = 0, 0
        for tok in m.group(2).split(","):
            w, v = field(tok)
            val, width = (val << w) | (v & ((1 << w) - 1)), width + w
        if width != 32:
            raise ValueError("%s: data[%d] is %d bits" % (path, n, width))
        words[n] = val
    if not words:
        raise ValueError("%s: no handler words" % path)
    return words


def program(xlen):
    sreg = "sd" if xlen == 64 else "sw"
    xb = xlen // 8
    n5 = "nop; nop; nop; nop; nop"
    # the handler uses x1, x6-x10 and x30 as scratch: keep pointers in s2/s3
    a = [".section .text.init", ".globl _start", "_start:",
         "    li s2, 0x%x" % SIG, "    li s3, 0x%x" % SCRATCH, "    li x2, 0x100",
         "    li s4, 0", "    " + n5,
         "    ecall", "    addi s4, s4, 1", "    addi s4, s4, 16", "    " + n5,
         "    lh a7, 1(s3)", "    addi s4, s4, 256", "    addi s4, s4, 1024", "    addi s4, s4, 1024",
         "    addi s4, s4, 1024", "    addi s4, s4, 1024", "    " + n5,
         "    %s s4, 0(s2)" % sreg, "    %s x1, %d(s2)" % (sreg, xb), "    %s x30, %d(s2)" % (sreg, 2 * xb),
         "    " + n5, "    li t0, 0x10010000", "    li t1, 1", "    sw t1, 0(t0)", "1:  j 1b"]
    return "\n".join(a) + "\n"


def build(xlen, words, work):
    src, elf, binf = (os.path.join(work, "rh%d.%s" % (xlen, e)) for e in ("S", "elf", "bin"))
    open(src, "w").write(program(xlen))
    march, mabi = ("rv64i_zicsr", "lp64") if xlen == 64 else ("rv32i_zicsr", "ilp32")
    subprocess.check_call([PREFIX + "gcc", "-march=" + march, "-mabi=" + mabi, "-nostdlib", "-nostartfiles",
                           "-T", os.path.join(ENV, "plugins/rv_im100/env/link.ld"), src, "-o", elf])
    subprocess.check_call([PREFIX + "objcopy", "-O", "binary", "-j", ".text.init", elf, binf])
    blob = open(binf, "rb").read()
    blob += b"\0" * (-len(blob) % 4)
    img = [int.from_bytes(blob[i:i + 4], "little") for i in range(0, len(blob), 4)]
    if len(img) >= HANDLER_WORD:
        raise ValueError("program overlaps the handler")
    img += [0x13] * (max(words) + 1 - len(img))          # nop filler
    for n, w in words.items():
        img[n] = w
    hexf = os.path.join(work, "rh_%d.hex" % abs(hash(tuple(sorted(words.items())))))
    open(hexf, "w").write("".join("%08x\n" % w for w in img))
    return hexf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlen", type=int, choices=(32, 64), required=True)
    ap.add_argument("pairs", nargs="+", help="SIM=Instruction_Memory.v")
    args = ap.parse_args()
    work = tempfile.mkdtemp(prefix="rom_handler_")
    xb = args.xlen // 8
    fails = 0
    print("%-34s %-8s %-10s %-8s %s" % ("sim", "handler", "ecall", "x1", "misaligned lh (informative)"))
    for pair in args.pairs:
        sim, imem = pair.split("=", 1)
        exe = sim if os.path.isfile(sim) else os.path.join(ENV, "build", sim, "Vsim_top")
        words = handler_words(imem)
        hexf = build(args.xlen, words, work)
        sig = os.path.join(work, "sig.txt")
        if os.path.exists(sig):
            os.remove(sig)
        out = subprocess.run([exe, "+HEX=" + hexf, "+SIG_BEGIN=%x" % SIG, "+SIG_END=%x" % (SIG + 3 * xb),
                              "+SIG_FILE=" + sig, "+MAX_CYCLES=200000"], capture_output=True, text=True).stdout
        w = [int(l, 16) for l in open(sig)] if os.path.exists(sig) else []
        if xb == 8:
            w = [w[k] | (w[k + 1] << 32) for k in range(0, len(w), 2)]
        halted = "code=0x00000001" in out
        s4, x1 = (w[0], w[1]) if len(w) >= 2 else (None, None)
        ok_ecall = halted and s4 is not None and (s4 & 0xFF) == 0x11
        ok_lh = halted and s4 is not None and (s4 >> 8) == 0x11
        fails += not ok_ecall
        print("%-34s %-8s %-10s %-8s %s" % (sim, "%d words" % len(words), "ok" if ok_ecall else "FAIL",
                                             "0x%x" % x1 if x1 is not None else "-",
                                             ("ok" if ok_lh else "fails") + "  (s4=%s)" % (hex(s4) if s4 is not None else "-")))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
