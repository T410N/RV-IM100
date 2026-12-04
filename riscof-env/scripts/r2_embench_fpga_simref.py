#!/usr/bin/env python3
"""Simulate the exact images of the 80 stub-free Embench FPGA builds (build/embench_fpga/<isa>/<bench>.mem,
sha256 checked against bitstream/r2_stubfree/embench/MANIFEST.csv) on build/socs_<variant>/Vsim_top.
Usage: scripts/r2_embench_fpga_simref.py OUTDIR  -> OUTDIR/embench_fpga_sim_r2.csv (the board reference)."""
import subprocess,re,os,csv,hashlib,sys
from concurrent.futures import ThreadPoolExecutor
ENV='/home/khwl/Desktop/RV-IM100/riscof-env'; ROOT=os.path.dirname(ENV); S=sys.argv[1]
man=list(csv.DictReader(open(f'{ROOT}/bitstream/r2_stubfree/embench/MANIFEST.csv')))
RE=re.compile(r'EMBENCH (\S+) cycles=(\d+) instret=(\d+) verify=(OK|FAIL)')
def one(r):
    v,b,isa=r['variant'],r['benchmark'],r['isa']
    mem=f'{ENV}/build/embench_fpga/{isa}/{b}.mem'
    img=hashlib.sha256(open(mem,'rb').read()).hexdigest()
    uart=f'{S}/{v}_{b}.uart'
    p=subprocess.run([f'{ENV}/build/socs_{v}/Vsim_top',f'+HEX={mem}','+HALT_ADDR=10012000',f'+UART={uart}','+MAX_CYCLES=400000000'],capture_output=True,text=True)
    m=RE.search(open(uart).read()) if os.path.exists(uart) else None
    return dict(variant=v,benchmark=b,sim_cycles=m and m[2],sim_instret=m and m[3],verify=m and m[4],
                image_sha256_matches_manifest=img==r['image_sha256'],rc=p.returncode)
with ThreadPoolExecutor(10) as ex: rows=list(ex.map(one,man))
w=csv.DictWriter(open(f'{S}/embench_fpga_sim_r2.csv','w',newline=''),fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
print('done',len(rows),'bad',[ (r['variant'],r['benchmark']) for r in rows if r['verify']!='OK' or not r['image_sha256_matches_manifest']])
