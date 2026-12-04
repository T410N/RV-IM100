#!/usr/bin/env python3
"""R2 stub-free ROM: remove the hand-written trap-handler stub from every
Instruction_Memory.v of the RV-IM100 tree.

The stub overwrites ROM words 7000.. (byte 0x6D60, mtvec's reset value) after
$readmemh: 13 words in the RV32I_5SP lineage form (7000-7012), 19 words in the
extended form (7000-7018).  No benchmark executes it; AAPG, RISCOF and the
directed trap tests install their own mtvec.  It made the ROM 8 RAMB36 instead
of 2 on Dhrystone, and it was present in some variants and not others.  mtvec's
reset value (CSR_File.v) is NOT changed, so the core RTL is untouched.

Lineage: the stub originates in the base core, so it is removed there and in
every copy that inherited it.  Copies without it are left unchanged.

Textual patch, asserted, idempotent:
  scripts/fix_remove_trap_stub.py [--check] [ROOT]      (ROOT default ../RV-IM100_RTL/project_files)
Skips .sweep/ (old R2 builds, read-only), archive/ and .memtest/ (experiments).
"""
import re, sys, pathlib, hashlib

MARK = "// R2: trap-handler stub at word 7000 removed (stub-free ROM); mtvec reset value unchanged, software installs its handler."
DATA = re.compile(r"^\s*data\[(\d+)\]\s*=.*;")

def strip_block_comments(s):
    return re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), s, flags=re.S)

def patch(text):
    """Return (new_text, words_removed) or (text, 0) if already stub-free."""
    lines = text.splitlines(keepends=True)
    live = strip_block_comments(text).splitlines()
    assert len(live) == len(lines)
    stub = [i for i, l in enumerate(live) if (m := DATA.match(l)) and 7000 <= int(m[1]) <= 7099]
    other = [i for i, l in enumerate(live) if DATA.match(l) and i not in stub]
    assert not other, f"live data[] writes outside the stub: {[lines[i].strip()[:40] for i in other]}"
    if not stub:
        return text, 0
    words = sorted(int(DATA.match(live[i])[1]) for i in stub)
    assert words in (list(range(7000, 7013)), list(range(7000, 7019))), f"unexpected stub words {words[0]}..{words[-1]} ({len(words)})"
    assert live.index(next(l for l in live if "$readmemh" in l)) < stub[0], "stub before $readmemh"
    # start: the stub's own comment header (a '// ───' rule plus 'Trap Handler'
    # lines) when there is one; some copies (RV32IM_6SP family) have none
    start = stub[0]
    while start > 0 and lines[start - 1].strip().startswith("//"):
        start -= 1
    if start < stub[0]:
        hdr = "".join(lines[start:stub[0]])
        assert "──" in hdr and "Trap Handler" in hdr, f"comment above the stub is not its header: {hdr.strip()[:80]}"
    end = stub[-1]
    # everything in [start, end] is a stub line, a // comment or blank
    for i in range(start, end + 1):
        t = lines[i].strip()
        assert i in stub or t == "" or t.startswith("//"), f"unexpected line in stub block: {t[:60]}"
    assert lines[end + 1].strip() == "end", f"stub block not followed by 'end': {lines[end + 1].strip()[:40]}"
    indent = re.match(r"\s*", lines[stub[0]])[0]
    nl = "\r\n" if lines[stub[0]].endswith("\r\n") else "\n"
    return "".join(lines[:start] + [indent + MARK + nl] + lines[end + 1:]), len(words)

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    root = pathlib.Path(args[0] if args else pathlib.Path(__file__).resolve().parents[2] / "RV-IM100_RTL" / "project_files")
    files = sorted(p for p in root.rglob("Instruction_Memory.v")
                   if not {".sweep", "archive", ".memtest", ".Xil"} & set(p.relative_to(root).parts))
    n = {13: 0, 19: 0, "clean": 0, "already": 0}
    for p in files:
        raw = p.read_bytes().decode("utf-8", errors="surrogateescape")
        new, k = patch(raw)
        if k == 0:
            n["already" if MARK in raw else "clean"] += 1
            continue
        n[k] += 1
        again, k2 = patch(new)
        assert k2 == 0 and again == new, f"not idempotent: {p}"
        if not check:
            p.write_bytes(new.encode("utf-8", errors="surrogateescape"))
        print(f"{'would patch' if check else 'patched'} {k:2d} words  {hashlib.md5(raw.encode('utf-8','surrogateescape')).hexdigest()[:8]} -> {hashlib.md5(new.encode('utf-8','surrogateescape')).hexdigest()[:8]}  {p.relative_to(root)}")
    print(f"files {len(files)}: 13-word {n[13]}, 19-word {n[19]}, never had a stub {n['clean']}, already stub-free {n['already']}")

if __name__ == "__main__":
    main()
