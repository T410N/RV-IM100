# R2 stub-free board results

Raw UART output from the stub-free bitstreams (`bitstream/r2_stubfree/`, tag `r2-rtl-freeze-3`).

- `soc/`: 32 files, Dhrystone and CoreMark. Each file is named after its bitstream.
- `embench/`: 16 files, one per variant. Each file covers that variant's 5 Embench bitstreams (80 in all).
- `index.csv`: every result file with its variant, benchmark, clock and bitstream.

**How to fill a file**
1. Program the bitstream named in the file header. Its sha256 is in the header and in the MANIFEST.
2. Paste the UART output, unedited, below the line `# ---- paste the raw UART output below this line ----`.
   - In an Embench file, paste all five benchmarks' outputs below the one paste line, in any order. Each output names its benchmark in its `EMBENCH` line.
3. Leave the `#` header untouched. It holds the simulation prediction to check against, and the parser skips it.

**What each benchmark must print**
- Dhrystone: the `Dhrystones per Second` line.
- CoreMark: the `Total ticks` and `Iterations` lines.
  - The true score is Iterations × clock / Total ticks.
  - The printed integer `Iterations/Sec` alone is not enough.
- Embench: the line `EMBENCH <bench> cycles=… instret=…`.
  - Both numbers must equal the simulation values in the header exactly.

**What happens next**
- The parsed values go into the yellow cells of `Research_data_R2_stubfree_1117.xlsx`, sheet "Board results (pending)".
- They are rebuilt with `riscof-env/scripts/r2_build_workbook.py`.
- A file that still ends at the paste line counts as not yet measured. An Embench benchmark with no `EMBENCH` line in its variant's file also counts as not yet measured.
- If a run is repeated, paste both outputs into the same file, the newer one last.
