#!/usr/bin/env python3
"""Backup workbook of the valid R2 data set (stub-free, tag r2-rtl-freeze-3).

Reads only committed CSVs and the read-only stub-free build tree; writes one .xlsx.
Raw values are blue, formulas black, links to another sheet green.

    <python with openpyxl> scripts/r2_build_workbook.py OUT.xlsx
"""
import csv, datetime, glob, hashlib, os, re, subprocess, sys
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
ENV = f'{ROOT}/riscof-env'
LOG = f'{ENV}/logs'
SWEEP = f'{ROOT}/RV-IM100_RTL/project_files/.sweep/r2_stubfree'
OUT = sys.argv[1]

F = 'Arial'
RAW = Font(name=F, size=10, color='0000FF')
FORM = Font(name=F, size=10, color='000000')
HDR = Font(name=F, size=10, bold=True)
TITLE = Font(name=F, size=12, bold=True)
NOTE = Font(name=F, size=9, italic=True, color='555555')
HFILL = PatternFill('solid', fgColor='D9D9D9')
YFILL = PatternFill('solid', fgColor='FFFF00')
SOURCES = []          # (sheet, path) for the provenance table


def rel(p):
    return os.path.relpath(p, ROOT)


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def rcsv(p, sheet):
    SOURCES.append((sheet, p))
    with open(p, newline='') as fh:
        return list(csv.DictReader(fh))


def num(v):
    if v is None:
        return None
    s = str(v).strip()
    if s in ('', '-', 'None'):
        return None if s != '-' else '-'
    try:
        x = float(s)
        return int(x) if re.fullmatch(r'[+-]?\d+', s) else x
    except ValueError:
        return s


def sheet(wb, name, title, notes, header, start=None):
    ws = wb.create_sheet(name)
    ws['A1'] = title
    ws['A1'].font = TITLE
    r = 2
    for n in notes:
        ws.cell(r, 1, n).font = NOTE
        r += 1
    r += 1
    for c, h in enumerate(header, 1):
        x = ws.cell(r, c, h)
        x.font, x.fill = HDR, HFILL
        x.alignment = Alignment(wrap_text=True, vertical='top')
    ws.freeze_panes = ws.cell(r + 1, 2)
    for c, h in enumerate(header, 1):
        ws.column_dimensions[L(c)].width = max(10, min(28, len(str(h)) + 2))
    ws.column_dimensions['A'].width = 30
    return ws, r + 1


def put(ws, r, c, v, fmt=None, font=None, fill=None):
    x = ws.cell(r, c, v)
    x.font = font or (FORM if isinstance(v, str) and v.startswith('=') else RAW)
    if fmt:
        x.number_format = fmt
    if fill:
        x.fill = fill
    return x


wb = openpyxl.Workbook()
wb.remove(wb.active)
readme = wb.create_sheet('README')

# ---------------------------------------------------------------- SoC builds
man = rcsv(f'{ROOT}/bitstream/r2_stubfree/MANIFEST.csv', 'SoC builds')
bram = {(r['variant'], r['benchmark']): r for r in rcsv(f'{LOG}/r2_e3_stubfree/bram_by_memory.csv', 'SoC builds')}
ws, r0 = sheet(wb, 'SoC builds', 'SoC builds: the 32 stub-free board builds (Dhrystone, CoreMark)', [
    'Source: bitstream/r2_stubfree/MANIFEST.csv (clock, WNS, images, hashes); utilization from each build\'s impl_1/*_utilization_placed.rpt '
    'in RV-IM100_RTL/project_files/.sweep/r2_stubfree; WNS after route_design from impl_1/runme.log; BRAM split from logs/r2_e3_stubfree/bram_by_memory.csv.',
    'Fmax = 1000 / (1000/clock - WNS), the method of Table II. WNS is the final value, after post-route phys_opt_design.',
    'Route-stage columns: the same build before post-route phys_opt_design (analysis of 2026-11-17). A negative route WNS means the build '
    'meets its run clock only after phys_opt.',
], ['key', 'variant', 'benchmark', 'run clock (MHz)', 'final WNS (ns)', 'SoC Fmax (MHz)', 'headroom', 'route_design WNS (ns)',
    'route-stage Fmax (MHz)', 'phys_opt gain', 'SoC LUT', 'SoC FF', 'DSP', 'BRAM tiles', 'BRAM data memory', 'BRAM fetch ROM',
    'BRAM ROM load-port copy', 'fetch ROM DOA_REG', 'R1 clock (MHz)', 'image', 'image words', 'image sha256', 'bitstream sha256'])
soc_row = {}
for i, m in enumerate(sorted(man, key=lambda m: (m['variant'], m['benchmark']))):
    r = r0 + i
    v, b = m['variant'], m['benchmark']
    d = f'{SWEEP}/{v}_{b}'
    util = open(glob.glob(f'{d}/*.runs/impl_1/*_utilization_placed.rpt')[0]).read()
    g = lambda pat: int(float(re.search(r'\|\s*' + pat + r'\s*\|\s*([\d.]+)', util).group(1)))
    log = open(glob.glob(f'{d}/*.runs/impl_1/runme.log')[0]).read()
    rw = float(re.findall(r'Post Routing Timing Summary \| WNS=\s*(-?[\d.]+)', log)[-1])
    e3 = bram[(v, b)]
    put(ws, r, 1, f'{v}_{b}'); put(ws, r, 2, v); put(ws, r, 3, b)
    put(ws, r, 4, float(m['clock_mhz']), '0.000'); put(ws, r, 5, float(m['wns_ns']), '+0.000;-0.000;0.000')
    put(ws, r, 6, f'=1000/(1000/D{r}-E{r})', '0.000'); put(ws, r, 7, f'=F{r}/D{r}-1', '0.00%')
    put(ws, r, 8, rw, '+0.000;-0.000;0.000'); put(ws, r, 9, f'=1000/(1000/D{r}-H{r})', '0.000')
    put(ws, r, 10, f'=F{r}/I{r}-1', '0.00%')
    put(ws, r, 11, g('Slice LUTs'), '#,##0'); put(ws, r, 12, g('Slice Registers'), '#,##0'); put(ws, r, 13, g('DSPs'))
    put(ws, r, 14, g('Block RAM Tile'))
    for c, k in ((15, 'data_memory'), (16, 'fetch_rom'), (17, 'rom_data_port_copy'), (18, 'fetch_rom_doa_reg')):
        put(ws, r, c, num(e3[k]))
    put(ws, r, 19, float(m['r1_clock_mhz']), '0.000'); put(ws, r, 20, m['image']); put(ws, r, 21, int(m['image_words']))
    put(ws, r, 22, m['image_sha256']); put(ws, r, 23, m['bit_sha256'])
    soc_row[(v, b)] = r
    if g('Block RAM Tile') != int(e3['bram_total']):
        sys.exit(f'BRAM mismatch {v} {b}')
SOC_LAST = r0 + len(man) - 1
SOC_FIRST = r0

# ---------------------------------------------------------------- core-only (E2)
e2 = rcsv(f'{LOG}/r2_e2/e2_postroute.csv', 'Core-only (E2)')
ws, r0 = sheet(wb, 'Core-only (E2)', 'Core-only: post-synthesis (used in the paper) and after route_design', [
    'Source: riscof-env/logs/r2_e2/e2_postroute.csv. Out of context, xc7a200tsbg484-1, 5 ns constraint. Core-only RTL has no instruction ROM, '
    'so the trap-stub removal does not affect it.',
    'Paper basis (decision D-2, 2026-11-17): post-synthesis everywhere; the route_design column is reported only within Table VII. '
    'Post-route phys_opt_design is not applied (it crashes Vivado 2025.2 on 10 of 24 jobs). PicoRV32 route Fmax is a lower bound.',
], ['core', 'synth Fmax (MHz)', 'synth LUT', 'synth FF', 'synth DSP', 'synth BRAM', 'route Fmax (MHz)', 'route LUT', 'route FF',
    'route DSP', 'route BRAM', 'route vs synth', 'synth matches reference run'])
for i, e in enumerate(e2):
    r = r0 + i
    put(ws, r, 1, e['job'])
    for c, k in enumerate(['synth_fmax', 'synth_lut', 'synth_ff', 'synth_dsp', 'synth_bram',
                           'route_fmax', 'route_lut', 'route_ff', 'route_dsp', 'route_bram'], 2):
        put(ws, r, c, num(e[k]), '0.000' if 'fmax' in k else '#,##0')
    put(ws, r, 12, f'=G{r}/B{r}-1', '+0.0%;-0.0%;0.0%'); put(ws, r, 13, e['synth_matches_ref'])

# ---------------------------------------------------------------- per iteration
it = rcsv(f'{LOG}/r2_iter/per_iteration_r2.csv', 'Per iteration (sim)')
ws, r0 = sheet(wb, 'Per iteration (sim)', 'Cycles and instructions per iteration, and the throughput they predict at the run clock', [
    'Source: riscof-env/logs/r2_iter/per_iteration_r2.csv (cycle-accurate RTL simulation of the board images; the simulation RTL is '
    'byte-identical before and after the stub removal). Run clocks are looked up in sheet "SoC builds".',
    'Predicted values are NOT board measurements; those are in sheets "Board SoC" and "Board Embench". DMIPS = Dhrystones/s / 1757.',
], ['variant', 'CoreMark cycles/iter', 'CoreMark instr/iter', 'CoreMark CPI', 'Dhrystone cycles/iter', 'Dhrystone instr/iter',
    'Dhrystone CPI', 'Dhrystone run clock (MHz)', 'pred. Dhrystones/s', 'pred. DMIPS', 'pred. DMIPS/MHz', 'CoreMark run clock (MHz)',
    'pred. CoreMark it/s', 'pred. CoreMark/MHz', 'R1 CoreMark cycles/iter', 'R1 Dhrystone cycles/iter', 'ELF CoreMark (sha256[:16])',
    'ELF Dhrystone (sha256[:16])', 'ELF same as R1'])
SB = "'SoC builds'"
look = lambda key_expr: f'INDEX({SB}!$D${SOC_FIRST}:$D${SOC_LAST},MATCH({key_expr},{SB}!$A${SOC_FIRST}:$A${SOC_LAST},0))'
for i, x in enumerate(it):
    r = r0 + i
    put(ws, r, 1, x['variant'])
    put(ws, r, 2, float(x['cm_cyc_per_iter']), '#,##0.0'); put(ws, r, 3, float(x['cm_instr_per_iter']), '#,##0.0')
    put(ws, r, 4, f'=B{r}/C{r}', '0.0000')
    put(ws, r, 5, float(x['dh_cyc_per_iter']), '#,##0.0'); put(ws, r, 6, float(x['dh_instr_per_iter']), '#,##0.0')
    put(ws, r, 7, f'=E{r}/F{r}', '0.0000')
    put(ws, r, 8, '=' + look('A%d&"_dhrystone"' % r), '0.000'); put(ws, r, 9, f'=H{r}*1000000/E{r}', '#,##0.0')
    put(ws, r, 10, "=I{0}/README!$B$12".format(r), '0.000'); put(ws, r, 11, f'=J{r}/H{r}', '0.0000')
    put(ws, r, 12, '=' + look('A%d&"_coremark"' % r), '0.000'); put(ws, r, 13, f'=L{r}*1000000/B{r}', '0.000')
    put(ws, r, 14, f'=M{r}/L{r}', '0.0000')
    put(ws, r, 15, float(x['r1_cm_cyc_per_iter']), '#,##0.0'); put(ws, r, 16, float(x['r1_dh_cyc_per_iter']), '#,##0.0')
    put(ws, r, 17, x['elf_cm10']); put(ws, r, 18, x['elf_dh1000']); put(ws, r, 19, x['elf_same_as_r1'])

# ---------------------------------------------------------------- Embench builds
eb = rcsv(f'{ROOT}/bitstream/r2_stubfree/embench/MANIFEST.csv', 'Embench FPGA builds')
ws, r0 = sheet(wb, 'Embench FPGA builds', 'Embench: the 80 stub-free FPGA builds (5 benchmarks x 16 variants)', [
    'Source: bitstream/r2_stubfree/embench/MANIFEST.csv. Build clock below the variant clock only where the benchmark needed it (note column).',
], ['key', 'variant', 'benchmark', 'ISA', 'variant clock (MHz)', 'build clock (MHz)', 'WNS (ns)', 'note', 'bitstream path',
    'image sha256', 'bitstream sha256'])
emb_row = {}
for i, x in enumerate(sorted(eb, key=lambda x: (x['variant'], x['benchmark']))):
    r = r0 + i
    put(ws, r, 1, f"{x['variant']}_{x['benchmark']}"); put(ws, r, 2, x['variant']); put(ws, r, 3, x['benchmark'])
    put(ws, r, 4, x['isa']); put(ws, r, 5, float(x['variant_clock_mhz']), '0.000'); put(ws, r, 6, float(x['build_clock_mhz']), '0.000')
    put(ws, r, 7, float(x['wns_ns']), '+0.000;-0.000;0.000'); put(ws, r, 8, x['note']); put(ws, r, 9, x['path'])
    put(ws, r, 10, x['image_sha256']); put(ws, r, 11, x['bit_sha256'])
    emb_row[(x['variant'], x['benchmark'])] = r
EMB_FIRST, EMB_LAST = r0, r0 + len(eb) - 1

# ---------------------------------------------------------------- Embench sim
es = rcsv(f'{LOG}/r2_embench_sim/embench_sim_r2_19x16.csv', 'Embench simulation')
ws, r0 = sheet(wb, 'Embench simulation', 'Embench-IoT in RTL simulation: 19 benchmarks x 16 variants', [
    'Source: riscof-env/logs/r2_embench_sim/embench_sim_r2_19x16.csv (images from build/embench and build/embench_12k).',
    'Not the board reference: the FPGA bitstreams carry the build/embench_fpga images, whose RV32 crc32 binary differs (sheet "Embench FPGA sim").',
], ['key', 'variant', 'benchmark', 'status', 'cycles', 'instret', 'CPI', 'R1 frozen cycles', 'R2 vs R1 cycles', 'source'])
sim_row = {}
for i, x in enumerate(es):
    r = r0 + i
    v = x['variant'].replace('socs_', '')
    put(ws, r, 1, f"{v}_{x['bench']}"); put(ws, r, 2, v); put(ws, r, 3, x['bench']); put(ws, r, 4, x['status'])
    put(ws, r, 5, num(x['cycles']), '#,##0'); put(ws, r, 6, num(x['instret']), '#,##0'); put(ws, r, 7, f'=E{r}/F{r}', '0.0000')
    put(ws, r, 8, num(x['r1_frozen_cycles']), '#,##0'); put(ws, r, 9, f'=E{r}/H{r}-1', '+0.0000%;-0.0000%;0.0000%')
    put(ws, r, 10, x['source'])
    sim_row[(v, x['bench'])] = r
SIM_FIRST, SIM_LAST = r0, r0 + len(es) - 1

# ---------------------------------------------------------------- Embench FPGA sim (the board reference)
efs = rcsv(f'{LOG}/r2_embench_fpga_sim/embench_fpga_sim_r2.csv', 'Embench FPGA sim')
ws, r0 = sheet(wb, 'Embench FPGA sim', 'Embench: RTL simulation of the exact images in the 80 FPGA bitstreams (the board reference)', [
    'Source: riscof-env/logs/r2_embench_fpga_sim/embench_fpga_sim_r2.csv, written by riscof-env/scripts/r2_embench_fpga_simref.py '
    '(build/embench_fpga/<isa>/<bench>.mem on build/socs_<variant>/Vsim_top, 2026-11-22).',
    'image matches = the simulated image\'s sha256 equals image_sha256 in bitstream/r2_stubfree/embench/MANIFEST.csv.',
], ['key', 'variant', 'benchmark', 'cycles', 'instret', 'verify', 'image matches bitstream manifest'])
fsim_row = {}
for i, x in enumerate(sorted(efs, key=lambda x: (x['variant'], x['benchmark']))):
    r = r0 + i
    put(ws, r, 1, f"{x['variant']}_{x['benchmark']}"); put(ws, r, 2, x['variant']); put(ws, r, 3, x['benchmark'])
    put(ws, r, 4, int(x['sim_cycles']), '#,##0'); put(ws, r, 5, int(x['sim_instret']), '#,##0'); put(ws, r, 6, x['verify'])
    put(ws, r, 7, x['image_sha256_matches_manifest'])
    fsim_row[(x['variant'], x['benchmark'])] = r

# ---------------------------------------------------------------- SAIF power
sp = rcsv(f'{LOG}/r2_power_r2_stubfree/r2_saif_power.csv', 'SAIF power')
cols = ['clock_mhz', 'total', 'dynamic', 'static', 'clocks', 'signals', 'logic', 'bram', 'dsp', 'pll', 'io', 'core_attr', 'core_inst',
        'imem', 'dmem', 'core_excl_mem', 'bram_tiles', 'coverage_pct', 'rtl_check', 'iter_per_s', 'r1_total', 'r1_core_attr']
ws, r0 = sheet(wb, 'SAIF power', 'Activity-based (SAIF v3) power of the 32 stub-free SoC builds (W)', [
    'Source: riscof-env/logs/r2_power_r2_stubfree/r2_saif_power.csv; captures in riscof-env/saif_stubfree. Netlist simulation without SDF.',
    'Energy per iteration = W / (iterations per second): uJ for Dhrystone, mJ for CoreMark.',
], ['key', 'variant', 'benchmark'] + cols + ['energy/iter total', 'energy/iter core-attributable', 'unit'])
for i, x in enumerate(sp):
    r = r0 + i
    put(ws, r, 1, x['key']); put(ws, r, 2, x['variant']); put(ws, r, 3, x['bench'])
    for c, k in enumerate(cols, 4):
        put(ws, r, c, num(x[k]), '0.000' if k not in ('bram_tiles', 'coverage_pct', 'rtl_check', 'iter_per_s') else None)
    ci, ct, cc = L(4 + cols.index('iter_per_s')), L(4 + cols.index('total')), L(4 + cols.index('core_attr'))
    k = 1e6 if x['bench'] == 'dhrystone' else 1e3
    put(ws, r, 4 + len(cols), f'={ct}{r}/{ci}{r}*{int(k)}', '0.00000')
    put(ws, r, 5 + len(cols), f'={cc}{r}/{ci}{r}*{int(k)}', '0.00000')
    put(ws, r, 6 + len(cols), 'uJ' if x['bench'] == 'dhrystone' else 'mJ')

# ---------------------------------------------------------------- energy summary, E4
for name, p, title in (('Energy summary', f'{LOG}/r2_power_r2_stubfree/r2_energy.csv', 'Energy per iteration by variant (script output)'),
                       ('E4 equal BRAM', f'{LOG}/r2_power_r2_stubfree/e4_equal_bram.csv',
                        'E4: energy of the RTL optimizations at equal BRAM counts (script output)')):
    rows = rcsv(p, name)
    ws, r0 = sheet(wb, name, title, [f'Source: {rel(p)}. Values as written by the analysis script.'], list(rows[0]))
    for i, x in enumerate(rows):
        for c, k in enumerate(rows[0], 1):
            put(ws, r0 + i, c, num(x[k]))

# ---------------------------------------------------------------- BRAM (E3)
rows = rcsv(f'{LOG}/r2_e3_stubfree/bram_by_memory.csv', 'BRAM (E3)')
ws, r0 = sheet(wb, 'BRAM (E3)', 'E3: RAMB36 tiles per memory in the 32 routed stub-free builds', [
    'Source: riscof-env/logs/r2_e3_stubfree/bram_by_memory.csv; analysis in revision_r2/E3_stubfree.md.'], list(rows[0]))
for i, x in enumerate(rows):
    for c, k in enumerate(rows[0], 1):
        put(ws, r0 + i, c, num(x[k]))

# ---------------------------------------------------------------- E1
for name, p, title in (('E1 summary', f'{LOG}/r2_e1/e1_summary.csv', 'E1: the 16 Dhrystone builds implemented 3 more times from a clean project'),
                       ('E1 runs', f'{LOG}/r2_e1/e1_runs.csv', 'E1: every run')):
    rows = rcsv(p, name)
    ws, r0 = sheet(wb, name, title, [f'Source: {rel(p)}; analysis in riscof-env/logs/r2_e1/E1.md.'], list(rows[0]))
    for i, x in enumerate(rows):
        for c, k in enumerate(rows[0], 1):
            put(ws, r0 + i, c, num(x[k]))

# ---------------------------------------------------------------- E2 validity
rows = rcsv(f'{LOG}/r2_e2/validity/e2_validity.csv', 'E2 validity')
ws, r0 = sheet(wb, 'E2 validity', 'E2: route status, DRC and check_timing of the routed core-only jobs', [
    'Source: riscof-env/logs/r2_e2/validity/e2_validity.csv; analysis in VALIDITY.md of the same folder.'], list(rows[0]))
for i, x in enumerate(rows):
    for c, k in enumerate(rows[0], 1):
        put(ws, r0 + i, c, num(x[k]))

# ---------------------------------------------------------------- AAPG vs Sail
rows = rcsv(f'{LOG}/r2_stubfree/pre_freeze/aapg_sail/aapg_vs_sail.csv', 'AAPG vs Sail')
ws, r0 = sheet(wb, 'AAPG vs Sail', 'Randomized programs (AAPG) compared with the Sail model on the identical ELF', [
    'Source: riscof-env/logs/r2_stubfree/pre_freeze/aapg_sail/aapg_vs_sail.csv. Sail d3370449 (Sail 0.20.2) configured with the SoC memory map.'],
    list(rows[0]))
for i, x in enumerate(rows):
    for c, k in enumerate(rows[0], 1):
        put(ws, r0 + i, c, num(x[k]))
AAPG_FIRST, AAPG_LAST = r0, r0 + len(rows) - 1
vcol = L(list(rows[0]).index('verdict') + 1)

# ---------------------------------------------------------------- board results
bd = {(x['set'], x['variant'], x['benchmark']): x for x in rcsv(f'{LOG}/r2_board/board_results.csv', 'Board SoC, Board Embench')}
LINK = Font(name=F, size=10, color='008000')
PI = "'Per iteration (sim)'"
ws, r0 = sheet(wb, 'Board SoC', 'Board runs of the 32 stub-free SoC bitstreams: Dhrystone and CoreMark', [
    'Source: riscof-env/logs/r2_board/board_results.csv, parsed by riscof-env/scripts/r2_parse_board.py from the raw UART output in '
    'r2_stubfree_results/soc/ (one run per bitstream).',
    'Timing clock = 1000 / period, the period rounded to 1 ps as in the timing report: the clock R1 used for the CoreMark score (Table III). '
    'CoreMark score = Iterations x timing clock / Total ticks (the printed integer Iterations/Sec is not used).',
    'Predicted: Dhrystones/s at the run clock, CoreMark cycles per iteration, both from sheet "Per iteration (sim)". '
    'R1: board values of the R1 bitstreams (revision_0922/T3), at the R1 clock in column R.',
], ['key', 'variant', 'benchmark', 'run clock (MHz)', 'timing clock (MHz)', 'predicted (sim)', 'board Dhrystones/s',
    'board Total ticks', 'board Iterations', 'board cycles/iter', 'board CoreMark it/s', 'CoreMark/MHz', 'board vs predicted',
    'DMIPS', 'DMIPS/MHz', 'crcfinal', 'validated', 'R1 clock (MHz)', 'R1 Dhrystones/s or Total ticks', 'R1 Iterations',
    'R1 score', 'R2 - R1 (Dhrystones/s or ticks)', 'R2 vs R1 score'])
r = r0
for (v, b), sr in sorted(soc_row.items()):
    x = bd[('soc', v, b)]
    put(ws, r, 1, f'{v}_{b}'); put(ws, r, 2, v); put(ws, r, 3, b)
    put(ws, r, 4, f"={SB}!D{sr}", '0.000', font=LINK)
    put(ws, r, 5, f'=1000/ROUND(1000/D{r},3)', '0.000000')
    put(ws, r, 18, float(x['r1_clock_mhz']), '0.000000'); put(ws, r, 19, int(x['r1_value']), '#,##0')
    if b == 'dhrystone':
        put(ws, r, 6, f"=INDEX({PI}!$I:$I,MATCH(B{r},{PI}!$A:$A,0))", '#,##0.0', font=LINK)
        put(ws, r, 7, int(x['dhrystones_per_s']), '#,##0')
        put(ws, r, 13, f'=G{r}/F{r}-1', '+0.000%;-0.000%;0.000%')
        put(ws, r, 14, f'=G{r}/README!$B$12', '0.000'); put(ws, r, 15, f'=N{r}/D{r}', '0.0000')
        put(ws, r, 21, f'=S{r}', '#,##0')
        put(ws, r, 22, f'=G{r}-S{r}', '+#,##0;-#,##0;0'); put(ws, r, 23, f'=G{r}/U{r}-1', '+0.00%;-0.00%;0.00%')
    else:
        put(ws, r, 6, f"=INDEX({PI}!$B:$B,MATCH(B{r},{PI}!$A:$A,0))", '#,##0.0', font=LINK)
        put(ws, r, 8, int(x['total_ticks']), '#,##0'); put(ws, r, 9, int(x['iterations']), '#,##0')
        put(ws, r, 10, f'=H{r}/I{r}', '#,##0.0'); put(ws, r, 11, f'=I{r}*E{r}*1000000/H{r}', '0.000')
        put(ws, r, 12, f'=K{r}/E{r}', '0.0000'); put(ws, r, 13, f'=J{r}/F{r}-1', '+0.000%;-0.000%;0.000%')
        put(ws, r, 16, x['crcfinal']); put(ws, r, 17, x['validated'] == 'True')
        put(ws, r, 20, int(x['r1_iterations']), '#,##0'); put(ws, r, 21, f'=T{r}*R{r}*1000000/S{r}', '0.000')
        put(ws, r, 22, f'=IF(I{r}=T{r},H{r}-S{r},"iterations differ")', '+#,##0;-#,##0;0')
        put(ws, r, 23, f'=K{r}/U{r}-1', '+0.00%;-0.00%;0.00%')
    r += 1
BSOC_FIRST, BSOC_LAST = r0, r - 1

EB = "'Embench FPGA builds'"
EF = "'Embench FPGA sim'"
ws, r0 = sheet(wb, 'Board Embench', 'Board runs of the 80 stub-free Embench bitstreams', [
    'Source: riscof-env/logs/r2_board/board_results.csv, parsed from r2_stubfree_results/embench/ (one file per variant, five benchmarks each).',
    'Board cycles and instret are mcycle and minstret over the timed region; both must equal sheet "Embench FPGA sim" exactly.',
    'Runtime = cycles / clock: at the build clock (the bitstream that ran) and at the variant clock (differs only for the reduced-clock builds). '
    'R1: board values of the R1 bitstreams (bitstream/embench/RV*/Done/).',
], ['key', 'variant', 'benchmark', 'variant clock (MHz)', 'build clock (MHz)', 'board cycles', 'board instret', 'verify',
    'sim cycles', 'sim instret', 'cycles exact', 'instret exact', 'CPI', 'runtime at build clock (ms)', 'runtime at variant clock (ms)',
    'R1 board cycles', 'R1 board instret', 'R2 - R1 cycles', 'R2 - R1 instret'])
r = r0
for (v, b), er in sorted(emb_row.items()):
    x = bd[('embench', v, b)]
    fr = fsim_row[(v, b)]
    put(ws, r, 1, f'{v}_{b}'); put(ws, r, 2, v); put(ws, r, 3, b)
    put(ws, r, 4, f"={EB}!E{er}", '0.000', font=LINK); put(ws, r, 5, f"={EB}!F{er}", '0.000', font=LINK)
    put(ws, r, 6, int(x['cycles']), '#,##0'); put(ws, r, 7, int(x['instret']), '#,##0'); put(ws, r, 8, x['verify'])
    put(ws, r, 9, f"={EF}!D{fr}", '#,##0', font=LINK); put(ws, r, 10, f"={EF}!E{fr}", '#,##0', font=LINK)
    put(ws, r, 11, f'=IF(F{r}=I{r},"EXACT","DIFF")'); put(ws, r, 12, f'=IF(G{r}=J{r},"EXACT","DIFF")')
    put(ws, r, 13, f'=F{r}/G{r}', '0.0000')
    put(ws, r, 14, f'=F{r}/(E{r}*1000)', '#,##0.000'); put(ws, r, 15, f'=F{r}/(D{r}*1000)', '#,##0.000')
    put(ws, r, 16, int(x['r1_value']), '#,##0'); put(ws, r, 17, int(x['r1_instret']), '#,##0')
    put(ws, r, 18, f'=F{r}-P{r}', '+#,##0;-#,##0;0'); put(ws, r, 19, f'=G{r}-Q{r}', '+#,##0;-#,##0;0')
    r += 1
BEMB_FIRST, BEMB_LAST = r0, r - 1

# ---------------------------------------------------------------- README
ws = readme
head = subprocess.run(['git', '-C', ROOT, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()
now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
ws['A1'] = 'RV-IM100 R2 data set (stub-free) - backup workbook'; ws['A1'].font = TITLE
info = [
    ('Built', f'{now} KST by riscof-env/scripts/r2_build_workbook.py at commit {head} (branch r2-stubfree)'),
    ('RTL', 'tag r2-rtl-freeze-3 (e6524eeb): trap stub removed, D1-D4 lineage fixes'),
    ('Raw data', 'read-only since 2026-11-16 09:47 KST; hashes in revision_r2/stubfree_data_manifest/ (60,830 files)'),
    ('Board runs', 'all 112 stub-free bitstreams on the board: sheets "Board SoC" (32) and "Board Embench" (80); raw UART output in r2_stubfree_results/'),
    ('Not included', 'old R2 data with the trap stub; R1 data (Research_data_0923_frozen.xlsx, unchanged)'),
    ('Colors', 'blue = value copied from a source file; black = formula; green = link to another sheet'),
    ('Verification', 'RISCOF 851/851 and riscv-tests 883/899 (riscof-env/logs/r2_aapg/riscof.log, rvtests.log); AAPG vs Sail: see below'),
    ('Paper basis', 'core-only Fmax post-synthesis (D-2); SoC Fmax after post-route phys_opt_design, at the run clock'),
]
for i, (k, v) in enumerate(info, 3):
    ws.cell(i, 1, k).font = HDR; ws.cell(i, 2, v).font = FORM
ws.cell(12, 1, 'DMIPS divisor').font = HDR
put(ws, 12, 2, 1757)
ws.cell(12, 3, 'Dhrystones/s per DMIPS (VAX 11/780 reference)').font = NOTE
ws.cell(13, 1, 'AAPG vs Sail MATCH').font = HDR
put(ws, 13, 2, f"=COUNTIF('AAPG vs Sail'!{vcol}{AAPG_FIRST}:{vcol}{AAPG_LAST},\"MATCH\")&\" / \"&ROWS('AAPG vs Sail'!{vcol}{AAPG_FIRST}:{vcol}{AAPG_LAST})")
ws.cell(14, 1, 'SoC builds meeting run clock').font = HDR
put(ws, 14, 2, f"=COUNTIF('SoC builds'!E{SOC_FIRST}:E{SOC_LAST},\">=0\")&\" / \"&ROWS('SoC builds'!E{SOC_FIRST}:E{SOC_LAST})")
ws.cell(15, 1, 'Board runs entered').font = HDR
put(ws, 15, 2, f"=(COUNT('Board SoC'!G{BSOC_FIRST}:G{BSOC_LAST})+COUNT('Board SoC'!H{BSOC_FIRST}:H{BSOC_LAST})+COUNT('Board Embench'!F{BEMB_FIRST}:F{BEMB_LAST}))&\" / {BSOC_LAST - BSOC_FIRST + 1 + BEMB_LAST - BEMB_FIRST + 1}\"")
ws.cell(16, 1, 'CoreMark validated').font = HDR
put(ws, 16, 2, f"=COUNTIF('Board SoC'!Q{BSOC_FIRST}:Q{BSOC_LAST},TRUE)&\" / \"&COUNTIF('Board SoC'!C{BSOC_FIRST}:C{BSOC_LAST},\"coremark\")")
ws.cell(17, 1, 'Embench cycles and instret exact').font = HDR
put(ws, 17, 2, f"=COUNTIFS('Board Embench'!K{BEMB_FIRST}:K{BEMB_LAST},\"EXACT\",'Board Embench'!L{BEMB_FIRST}:L{BEMB_LAST},\"EXACT\")&\" / {BEMB_LAST - BEMB_FIRST + 1}\"")
r = 19
for c, h in enumerate(['sheet', 'source file', 'sha256'], 1):
    x = ws.cell(r, c, h); x.font, x.fill = HDR, HFILL
seen = set()
for s, p in SOURCES:
    if (s, p) in seen:
        continue
    seen.add((s, p)); r += 1
    ws.cell(r, 1, s).font = FORM; ws.cell(r, 2, rel(p)).font = FORM; ws.cell(r, 3, sha(p)).font = FORM
r += 1
ws.cell(r, 1, 'SoC builds').font = FORM
ws.cell(r, 2, 'RV-IM100_RTL/project_files/.sweep/r2_stubfree/<build>/*.runs/impl_1/{*_utilization_placed.rpt, runme.log} (hashed in the manifest)').font = FORM
ws.column_dimensions['A'].width = 30; ws.column_dimensions['B'].width = 95; ws.column_dimensions['C'].width = 66
for w in wb.worksheets:
    w.sheet_view.zoomScale = 90
wb.save(OUT)
print('wrote', OUT)
