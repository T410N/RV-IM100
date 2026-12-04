import os, sys
sys.path.insert(0, "scripts")
import run_rvtests as R
from variants import all_variants
S = sys.argv[1]
for v in all_variants():
    dut = os.path.join(R.ENV, "build", v["name"], "Vsim_top")
    x = v["xlen"]
    row = [v["name"]]
    for suite, name in (("rv%dui" % x, "ma_data"), ("rv%dmi" % x, "ma_addr")):
        src = os.path.join(R.ISA_DIR, suite, name + ".S")
        r = R.run_one(v, suite, name, src, os.path.join(S, "ma", v["name"]), dut)
        row.append("%s %s:%s %s" % (name, suite, r[2], r[3]))
    print("  ".join(row), flush=True)
