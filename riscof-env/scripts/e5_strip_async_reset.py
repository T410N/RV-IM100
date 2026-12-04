#!/usr/bin/env python3
"""E5 ablation (not an RTL fix): remove the asynchronous reset from the pipeline registers of
an IM_6SP copy, nothing else.  'always @(posedge clk or posedge reset)' becomes
'always @(posedge clk)', and the 'if (reset) begin ... end else' prefix is dropped, so the
block starts at the existing 'if (clk_enable)'.  Flush, stall and clock enable are untouched.
Asserts one match per pipeline-register file.   e5_strip_async_reset.py <modules dir>"""
import pathlib, re, sys
d = pathlib.Path(sys.argv[1]); done = 0
for f in sorted(d.glob("*_Register.v")):
    t = f.read_text(errors="replace")
    pat = re.compile(r"always @\(posedge clk or posedge reset\) begin\s*\n(\s*)if \(reset\) begin\n(?:[^\n]*<=[^\n]*\n|\s*\n|\s*//[^\n]*\n)*?\s*end\s*\n\s*else if \(clk_enable\) begin")
    n = len(pat.findall(t))
    if "posedge reset" not in t:
        continue
    assert n == 1, (f.name, n)
    t = pat.sub("always @(posedge clk) begin\n\\1if (clk_enable) begin", t)
    assert "posedge reset" not in t and "if (reset)" not in t, f.name
    f.write_text(t); done += 1; print("stripped", f.name)
print(done, "files")
