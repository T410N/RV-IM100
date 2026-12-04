#!/usr/bin/env python3
"""T10 on the R2 RTL: dynamic instruction mix per iteration, from logs/r2_iter/iter_results_r2.jsonl.

Per-iteration value = (region(N2) - region(N1)) / (N2 - N1) for CoreMark (10, 20 iterations) and
Dhrystone (1000, 2000), which cancels every fixed overhead; counts exclude NOP, as minstret does.
Same columns as revision_0922/T10/t10_dynamic_mix.csv. A value is reported per ISA only if every
variant of that ISA gives the same per-iteration count; otherwise the modal value is written and
same_on_all_variants is False (the variants are listed in differs_on).

    scripts/r2_t10_mix.py  -> logs/r2_t10/t10_dynamic_mix_r2.csv
"""
import collections, csv, json, os
ENV = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
R = {}
for l in open(f'{ENV}/logs/r2_iter/iter_results_r2.jsonl'):
    d = json.loads(l); R[(d['variant'], d['bench'], d['iters'])] = d
isa = lambda v: {'RV32I_': 'rv32i', 'RV32IM': 'rv32im', 'RV64I_': 'rv64i', 'RV64IM': 'rv64im'}[v[:6]]
KEYS = ['branch', 'jal', 'jalr', 'load', 'store', 'mul', 'div', 'wsuffix', 'rv64_mem']
NS = {'coremark': (10, 20), 'dhrystone': (1000, 2000)}
per = collections.defaultdict(dict)
for v in sorted({k[0] for k in R}):
    for b, (n1, n2) in NS.items():
        a, c = R[(v, b, n1)], R[(v, b, n2)]
        row = {'instr_per_iter': round((c['region_instret'] - a['region_instret']) / (n2 - n1), 1)}
        for k in KEYS:
            row[k] = round((c['mix'].get(k, 0) - a['mix'].get(k, 0)) / (n2 - n1), 1)
        per[(isa(v), b)][v] = row
out = []
for (i, b) in [(i, b) for i in ('rv32i', 'rv32im', 'rv64i', 'rv64im') for b in ('dhrystone', 'coremark')]:
    vs = per[(i, b)]
    tup = collections.Counter(tuple(r.items()) for r in vs.values())
    modal = dict(tup.most_common(1)[0][0])
    differs = [v for v, r in vs.items() if r != modal]
    row = dict(isa=i, bench=b, instr_per_iter=modal['instr_per_iter'])
    for k in KEYS:
        name = {'wsuffix': 'wsuffix', 'rv64_mem': 'rv64_mem'}.get(k, k)
        row[name] = modal[k]; row[f'{name}_pct'] = round(100 * modal[k] / modal['instr_per_iter'], 2)
    row.update(same_on_all_variants=not differs, variants_checked=len(vs), differs_on=' '.join(differs))
    out.append(row)
os.makedirs(f'{ENV}/logs/r2_t10', exist_ok=True)
with open(f'{ENV}/logs/r2_t10/t10_dynamic_mix_r2.csv', 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0]), lineterminator='\n'); w.writeheader(); w.writerows(out)
for r in out:
    print(r['isa'], r['bench'], r['instr_per_iter'], r['same_on_all_variants'], r['differs_on'])
