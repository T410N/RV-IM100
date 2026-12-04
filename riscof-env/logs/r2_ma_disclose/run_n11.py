import os, re, sys, subprocess
sys.path.insert(0, "scripts")
import run_rvtests as R
from variants import all_variants
S = sys.argv[1]
for v in all_variants():
    x = v["xlen"]; suite = "rv%dmi" % x
    for tag, src in (("orig", os.path.join(R.ISA_DIR, suite, "ma_addr.S")),
                     ("nops", os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe", suite, "ma_addr.S"))):
        wd = os.path.join(S, "n11", tag, v["name"])
        r = R.run_one(v, suite, "ma_addr", src, wd, os.path.join(R.ENV, "build", v["name"], "Vsim_top"))
        d = os.path.join(wd, suite, "ma_addr")
        dis = {}
        for l in subprocess.run([R.TOOLS + "/" + R.PREFIX + "objdump", "-d", d + "/test.elf"], capture_output=True, text=True).stdout.splitlines():
            m = re.match(r"\s*([0-9a-f]+):\s+[0-9a-f]+\s+(\S+)", l)
            if m: dis[int(m.group(1), 16)] = m.group(2)
        tr = os.path.join(d, "trace.txt")
        subprocess.run([os.path.join(R.ENV, "build", v["name"], "Vsim_top"), "+HEX=" + d + "/test.hex", "+TRACE=" + tr, "+MAX_CYCLES=200000"], capture_output=True)
        pcs = []
        for l in open(tr):
            pc = int(l.split()[1], 16)
            if pc == 0 and pcs: continue
            if not pcs or pcs[-1] != pc: pcs.append(pc)
        info = "no mret"
        for i, p in enumerate(pcs):
            if dis.get(p) == "mret":
                shadow = []
                j = i + 1
                while j < len(pcs) and pcs[j] > p and pcs[j] < p + 0x40: shadow.append(dis.get(pcs[j])); j += 1
                ret = pcs[j] if j < len(pcs) else None
                info = "after mret: %d shadow %s, returns to 0x%x" % (len(shadow), shadow, ret)
                # trap pc = instruction before handler entry; find first trap entry
                break
        print("%-28s %-5s %-5s %-22s %s" % (v["name"], tag, r[2], r[3], info), flush=True)
