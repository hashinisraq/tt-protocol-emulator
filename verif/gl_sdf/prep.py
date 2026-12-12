# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Prepare inputs for the Icarus SDF run (M2 G4); both transformations are recorded here.

    python3 prep.py models <pdk_verilog_dir> <out_dir>
    python3 prep.py sdf <in.sdf> <out.sdf>

models: Icarus 12 does not evaluate timing checks and leaves the "delayed_*" nets of
  $setuphold / $recrem undriven, which would make every flop X. The copy removes the timing
  checks ($setuphold, $setup, $hold, $recrem, $recovery, $removal, $width, $period) and ties
  each delayed_<x> to <x>. Path delays (the specify paths that the SDF annotates) are kept.
  Setup / hold / recovery are not checked in simulation; they are covered by signed-off STA.
sdf:  Icarus annotates IOPATH delays and ignores INTERCONNECT. Each INTERCONNECT delay into a
  cell input pin is added to every IOPATH of that cell that starts at the same pin (the larger
  of its rise / fall value to both output edges, so never optimistic). Interconnect into pins
  without an IOPATH (D of flops: timing checks only) and into top-level output ports cannot be
  folded and are reported; their largest value is printed. TIMINGCHECK blocks are removed.
"""
import os
import re
import sys

TRIP = r"\(([-\d.]*):([-\d.]*):([-\d.]*)\)"


def models(src_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for fn in ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v"):
        s = open(os.path.join(src_dir, fn)).read()
        if fn.endswith("stdcell.v"):
            s = re.sub(r"^\s*\$(setuphold|setup|hold|recrem|recovery|removal|width|period)\b[^;]*;\s*$",
                       "", s, flags=re.M)
            out, n = [], 0
            for mod in re.split(r"(?=^module )", s, flags=re.M):
                names = sorted(set(re.findall(r"\bdelayed_(\w+)", mod)))
                if names:
                    tie = "".join(f"    assign delayed_{x} = {x};\n" for x in names)
                    mod = mod.replace("\n    specify", "\n" + tie + "    specify", 1) \
                        if "\n    specify" in mod else mod.replace("endmodule", tie + "endmodule", 1)
                    n += 1
                out.append(mod)
            s = "".join(out)
            print(f"models: timing checks removed, delayed nets tied in {n} cells")
        open(os.path.join(out_dir, fn), "w").write(s)


def fmt(v):
    return f"({v:.3f}:{v:.3f}:{v:.3f})"


def sdf(src, dst):
    txt = open(src).read()
    add, unfold = {}, []
    for m in re.finditer(r"\(INTERCONNECT (\S+) (\S+) " + TRIP + r" " + TRIP + r"\)", txt):
        g = [float(x) for x in m.groups()[2:] if x != ""]
        d = max(g)
        dst_pin = m.group(2)
        if "." in dst_pin:
            inst, pin = dst_pin.rsplit(".", 1)
            add[(inst.replace("\\", ""), pin)] = d
        else:
            unfold.append((dst_pin, d))
    txt = re.sub(r"\n\s*\(INTERCONNECT [^\n]*", "", txt)
    txt = re.sub(r"\n\s*\(TIMINGCHECK\n(?:.*\n)*?\s*\)\n", "\n", txt)
    # the top cell held only INTERCONNECT entries; an empty ABSOLUTE block is a syntax error
    txt = re.sub(r"\n \(CELL\n\s*\(CELLTYPE \"[^\"]*\"\)\n\s*\(INSTANCE\)\n\s*\(DELAY\n\s*\(ABSOLUTE\n\s*\)\n\s*\)\n \)", "", txt)
    out, inst, used = [], None, set()
    for line in txt.split("\n"):
        mi = re.search(r"\(INSTANCE\s*([^)]*)\)", line)
        if mi:
            inst = mi.group(1).strip().replace("\\", "")
        mo = re.match(r"(\s*\(IOPATH )(\(posedge \w+\)|\(negedge \w+\)|\w+)( \w+ )(.*)\)\s*$", line)
        if mo and inst:
            pin = re.sub(r"\((?:pos|neg)edge (\w+)\)", r"\1", mo.group(2))
            extra = add.get((inst, pin), 0.0)
            if (inst, pin) in add:
                used.add((inst, pin))

                def bump(t):
                    v = [x for x in t.group(0)[1:-1].split(":")]
                    return fmt(max(float(x) for x in v if x) + extra) if any(v) else t.group(0)
                line = mo.group(1) + mo.group(2) + mo.group(3) + re.sub(r"\([-\d.:]*\)", bump, mo.group(4)) + ")"
        out.append(line)
    open(dst, "w").write("\n".join(out))
    left = [(k, v) for k, v in add.items() if k not in used]
    print(f"sdf: {len(add)} interconnect delays into cell pins, {len(used)} folded into IOPATHs, "
          f"{len(left)} into pins without an IOPATH (max {max([v for _, v in left] or [0]):.3f} ns), "
          f"{len(unfold)} into output ports (max {max([v for _, v in unfold] or [0]):.3f} ns)")


if __name__ == "__main__":
    {"models": models, "sdf": sdf}[sys.argv[1]](*sys.argv[2:])
