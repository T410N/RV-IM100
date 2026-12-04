#!/usr/bin/env python3
"""Parse the stub-free board runs (r2_stubfree_results/) into one CSV, with the R1 board values beside them.

Reads each result file by basename, in any subfolder of soc/ or embench/ (the user moves finished files
into Done*/ folders). Only the text below the paste line counts as board output; if a run was repeated,
the last output wins. Each Embench file holds the five benchmarks of one variant, matched by the
benchmark name in its "EMBENCH <bench> cycles=... instret=..." line.

R1 board values: CoreMark revision_0922/T3/T3_board_coremark_ticks.csv, Dhrystone the master values in
revision_0922/T3/T3_fragment_corrected_coremark.csv, Embench bitstream/embench/RV*/Done/<variant>/*.csv.

    scripts/r2_parse_board.py   -> logs/r2_board/board_results.csv   (fails if any of the 112 is missing)
"""
import csv, glob, hashlib, os, re, sys

ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ROOT = os.path.dirname(ENV)
RES = f'{ROOT}/r2_stubfree_results'
OUT = f'{ENV}/logs/r2_board/board_results.csv'
MARK = '# ---- paste'


def body(path):
    t = open(path).read()
    if MARK not in t:
        sys.exit(f'{path}: no paste line')
    return t.split(MARK, 1)[1].split('\n', 1)[1]


def last(pat, text, cast=str):
    m = re.findall(pat, text)
    return cast(m[-1]) if m else ''


files = {os.path.basename(p): p for p in glob.glob(f'{RES}/**/*.txt', recursive=True)}
index = list(csv.DictReader(open(f'{RES}/index.csv')))

r1cm = {r['variant']: r for r in csv.DictReader(open(f'{ROOT}/revision_0922/T3/T3_board_coremark_ticks.csv'))}
r1dh = {r['variant']: r for r in csv.DictReader(open(f'{ROOT}/revision_0922/T3/T3_fragment_corrected_coremark.csv'))}
r1em = {}
for p in glob.glob(f'{ROOT}/bitstream/embench/RV*/Done/*/*.csv'):
    if '/Errors/' not in p:
        for r in csv.DictReader(open(p)):
            r1em[(r['architecture'], r['benchmark'])] = r

rows, missing = [], []
for ix in index:
    s, v, b = ix['set'], ix['variant'], ix['benchmark']
    name = os.path.basename(ix['result_file'])
    if name not in files:
        sys.exit(f'result file not found: {name}')
    p = files[name]
    t = body(p)
    row = dict(set=s, variant=v, benchmark=b, clock_mhz=ix['clock_mhz'], bitstream=ix['bitstream'],
               result_file=os.path.relpath(p, ROOT), result_sha256=hashlib.sha256(open(p, 'rb').read()).hexdigest(),
               runs='', dhrystones_per_s='', total_ticks='', iterations='', crcfinal='', validated='',
               cycles='', instret='', verify='', r1_value='', r1_iterations='', r1_clock_mhz='', r1_instret='')
    if s == 'soc' and b == 'dhrystone':
        row['runs'] = t.count('Dhrystone Benchmark')
        row['dhrystones_per_s'] = last(r'Dhrystones per Second:\s*(\d+)', t)
        row['r1_value'] = r1dh[v]['master Dhrystones/s']; row['r1_clock_mhz'] = r1dh[v]['Dhrystone run MHz']
        ok = row['dhrystones_per_s'] != ''
    elif s == 'soc':
        row['runs'] = t.count('CoreMark Size')
        row['total_ticks'] = last(r'Total ticks\s*:\s*(\d+)', t)
        row['iterations'] = last(r'Iterations\s*:\s*(\d+)', t)
        row['crcfinal'] = last(r'crcfinal\s*:\s*(0x[0-9a-fA-F]+)', t)
        row['validated'] = 'Correct operation validated' in t.split('CoreMark Size')[-1]
        row['r1_value'] = r1cm[v]['board_total_ticks']; row['r1_iterations'] = r1cm[v]['iterations']
        row['r1_clock_mhz'] = r1cm[v]['run_MHz']
        ok = row['total_ticks'] != '' and row['iterations'] != ''
    else:
        m = re.findall(rf'EMBENCH {re.escape(b)} cycles=(\d+) instret=(\d+) verify=(\S+)', t)
        row['runs'] = len(m)
        if m:
            row['cycles'], row['instret'], row['verify'] = m[-1]
        r1 = r1em.get((v, b))
        if r1:
            row['r1_value'], row['r1_instret'] = r1['cycles'], r1['instret']
        ok = bool(m)
    if not ok:
        missing.append(f'{v} {b}')
    rows.append(row)

if missing:
    sys.exit(f'{len(missing)} not measured: ' + ', '.join(missing))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader(); w.writerows(rows)
print(f'wrote {os.path.relpath(OUT, ROOT)}: {len(rows)} rows')
