#!/usr/bin/env python3
"""Locate the PC in a post-implementation netlist: the ProgramCounter output bus
driven by the pc_reg flip-flops.  Prints "<bus> <width> <offset>", where offset is
the PC bit held in bit 0 of the bus (Vivado drops constant low PC bits).
    scripts/saif_pcport.py netlist.v"""
import re,sys,collections
def pc_port(netlist):
    """(bus name, width, bit offset) of the ProgramCounter output driven by the pc_reg flip-flops."""
    body=[]; inside=False
    for line in open(netlist,errors="replace"):
        if line.startswith("module ProgramCounter"): inside=True
        elif inside and line.startswith("endmodule"): break
        if inside: body.append(line)
    txt="".join(body)
    outs={}
    for m in re.finditer(r"^\s*output (?:\[(\d+):0\])?(\\\S+ |\w+);",txt,re.M):
        outs[m.group(2).strip()]=int(m.group(1))+1 if m.group(1) else 1
    # cells: (FD.. ) \pc_reg[i] ( ... .Q(<net>[j]) ... );
    hits=collections.Counter(); offs=collections.Counter()
    for m in re.finditer(r"\\pc_reg\[(\d+)\] \s*\((.*?)\);",txt,re.S):
        q=re.search(r"\.Q\((\\\S+ |\w+)\s*(?:\[(\d+)\])?\)",m.group(2))
        if q and q.group(1).strip() in outs:
            hits[q.group(1).strip()]+=1; offs[(q.group(1).strip(), int(m.group(1))-int(q.group(2) or 0))]+=1
    if not hits: return None
    bus=hits.most_common(1)[0][0]
    off=max((v,k[1]) for k,v in offs.items() if k[0]==bus)[1]
    return bus, outs[bus], off
def pc_bitmap(netlist, bus):
    """{bus bit j: PC bit i} for the pc_reg flip-flops that drive `bus`.  The bus is not
    always a contiguous PC slice: on RV64IM_6SP, Q[4:0] = PC[4:0] and Q[60:5] = PC[63:6],
    with PC[5] on a separate net, so a single offset misreads every address above bit 5."""
    body=[]; inside=False
    for line in open(netlist,errors="replace"):
        if line.startswith("module ProgramCounter"): inside=True
        elif inside and line.startswith("endmodule"): break
        if inside: body.append(line)
    txt="".join(body); m_={}
    for m in re.finditer(r"\\pc_reg\[(\d+)\] \s*\((.*?)\);",txt,re.S):
        q=re.search(r"\.Q\((\\\S+ |\w+)\s*(?:\[(\d+)\])?\)",m.group(2))
        if q and q.group(1).strip()==bus.strip():
            m_[int(q.group(2) or 0)]=int(m.group(1))
    return m_
if __name__ == "__main__":
    r = pc_port(sys.argv[1])
    if r: print(*r)
