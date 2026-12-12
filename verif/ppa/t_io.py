# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""On-die part of the SPI T_IO budget from a routed netlist and its post-route SDF (M2 G5).

    python3 verif/ppa/t_io.py <final.nl.v> <corner.sdf> [<corner.sdf> ...]

Paths (docs/isa.md section 9: T_IO = SCK input path + MISO clock-to-Q + MISO output path +
board delay):
  in   ui_in[0] (SCK) -> D of the first synchronizer flop u_spi.sck_s[0], rise and fall
  clk  clk -> CLK of that synchronizer flop, and clk -> CLK of the MISO flop
  ckq  CLK -> Q of the MISO flop (the flop that drives uo_out[7])
  out  MISO flop Q -> uo_out[7]
Each path is the sum of the SDF INTERCONNECT and IOPATH delays along it (inverting cells
swap rise and fall; the SCK path includes the AND gate of the synchronous reset). The worst value of each min:typ:max
triplet is used. Reported per corner:
  T_IO,die (spec form)      = in(max of rise/fall) + ckq + out
  T_IO,die (with clocks)    = in - clk(sync) + clk(miso) + ckq + out
  t_dcd,die                 = |in(rise) - in(fall)|
This is the part inside the user macro only. The Tiny Tapeout chip adds its pad ring, input
and output multiplexers and the board; those are not in this netlist and are not measured
here. So these numbers are a lower bound of T_IO, not a measurement of it.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from routed_compare import Netlist     # noqa: E402

TRIP = r"\(([-\d.]*):([-\d.]*):([-\d.]*)\)"


def worst(t):
    return max(float(x) for x in t if x != "")


def parse_sdf(fn):
    ic, io = {}, {}
    inst = None
    rx_ic = re.compile(r"\(INTERCONNECT (\S+) (\S+) " + TRIP + r" " + TRIP + r"\)")
    rx_io = re.compile(r"\(IOPATH (\(posedge \w+\)|\(negedge \w+\)|\w+) (\w+) " + TRIP + r" " + TRIP + r"\)")
    with open(fn) as f:
        for line in f:
            if "(INSTANCE" in line:
                m = re.search(r"\(INSTANCE\s*([^)]*)\)", line)
                inst = m.group(1).strip().replace("\\", "") if m else None
                continue
            if "INTERCONNECT" in line:
                m = rx_ic.search(line)
                if m:
                    g = m.groups()
                    ic[(m.group(1).replace("\\", ""), m.group(2).replace("\\", ""))] = (worst(g[2:5]), worst(g[5:8]))
                continue
            if "IOPATH" in line and inst:
                m = rx_io.search(line)
                if m:
                    src = re.sub(r"\((?:pos|neg)edge (\w+)\)", r"\1", m.group(1))
                    g = m.groups()
                    k = (inst, src, m.group(2))
                    r, fa = worst(g[2:5]), worst(g[5:8])
                    old = io.get(k, (0.0, 0.0))
                    io[k] = (max(old[0], r), max(old[1], fa))
    return ic, io


def pin_name(inst, pin):
    return f"{inst}.{pin}"


def walk_back(N, net, stop):
    """From a net, follow single drivers back through buffers / inverters until stop(inst)."""
    hops = []
    for _ in range(64):
        inst, opin = N.drv[net]
        cell, pins = N.inst[inst]
        if stop(inst, cell):
            return inst, opin, list(reversed(hops))
        ipin = "A" if "A" in pins else None
        assert ipin, (inst, cell)
        hops.append((inst, cell, ipin, opin, pins[ipin], net))
        net = pins[ipin]
    raise RuntimeError("path too long")


def find_path(N, net, target, depth=12):
    """Combinational path from target back to net (list of hops, target side first), through
    any non-sequential cells; for a multi-input cell, the input pin whose cone has target."""
    if net == target:
        return []
    if depth == 0 or net not in N.drv:
        return None
    inst, opin = N.drv[net]
    cell, pins = N.inst[inst]
    if "df" in cell:
        return None
    for ipin, inet in pins.items():
        if ipin in N.OUT:
            continue
        sub = find_path(N, inet, target, depth - 1)
        if sub is not None:
            return sub + [(inst, cell, ipin, opin, inet, net)]
    return None


def path_delay(ic, io, start_pin, hops, end_pin, edge):
    """edge: 0 rise / 1 fall at the start. Returns (delay, edge at the end)."""
    d, e, src = 0.0, edge, start_pin
    for inst, cell, ipin, opin, _, _ in hops:
        d += ic[(src, pin_name(inst, ipin))][e]
        oe = 1 - e if re.search(r"_(inv|clkinv|nand|nor)", cell) else e
        d += io[(inst, ipin, opin)][oe]
        e, src = oe, pin_name(inst, opin)
    d += ic[(src, end_pin)][e]
    return d, e


def main(nl, sdfs):
    N = Netlist(nl)
    is_ff = lambda i, c: "df" in c                                    # noqa: E731
    # MISO: back from uo_out[7] to its flop
    miso_ff, miso_q, out_hops = walk_back(N, "uo_out[7]", is_ff)
    # SCK input: forward from ui_in[0] to the D of the flop whose Q is u_spi.sck_s[0]
    sync_ff = next(i for i, (c, p) in N.inst.items() if p.get("Q") == "u_spi.sck_s[0]")
    in_hops = find_path(N, N.inst[sync_ff][1]["D"], "ui_in[0]")
    clk_hops = {}
    for ff in (sync_ff, miso_ff):
        hops, net = [], N.inst[ff][1]["CLK"]
        while net != "clk":
            inst, opin = N.drv[net]
            cell, pins = N.inst[inst]
            assert re.search(r"_(buf|inv|clkbuf|clkinv)", cell), (inst, cell)
            hops.append((inst, cell, "A", opin, pins["A"], net))
            net = pins["A"]
        clk_hops[ff] = list(reversed(hops))

    print(f"netlist: {os.path.basename(nl)}")
    print(f"MISO flop {miso_ff} ({N.inst[miso_ff][0]}, Q net {N.inst[miso_ff][1]['Q']}), {len(out_hops)} cells to uo_out[7]")
    print(f"SCK sync flop {sync_ff} ({N.inst[sync_ff][0]}), {len(in_hops)} cells from ui_in[0]: "
          + ", ".join(c for _, c, *_ in in_hops))
    print(f"clock cells: sync {len(clk_hops[sync_ff])}, miso {len(clk_hops[miso_ff])}")
    print()
    print("| corner | in rise | in fall | t_dcd,die | clk->sync CLK | clk->MISO CLK | CLK->Q | out | T_IO,die spec form | T_IO,die with clocks |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for sdf in sdfs:
        ic, io = parse_sdf(sdf)
        corner = re.search(r"__(\w+)\.sdf$", sdf).group(1)
        in_r, _ = path_delay(ic, io, "ui_in[0]", in_hops, pin_name(sync_ff, "D"), 0)
        in_f, _ = path_delay(ic, io, "ui_in[0]", in_hops, pin_name(sync_ff, "D"), 1)
        c_s = max(path_delay(ic, io, "clk", clk_hops[sync_ff], pin_name(sync_ff, "CLK"), 0)[0], 0)
        c_m = max(path_delay(ic, io, "clk", clk_hops[miso_ff], pin_name(miso_ff, "CLK"), 0)[0], 0)
        ckq = max(io[(miso_ff, "CLK", "Q")])
        out = max(path_delay(ic, io, pin_name(miso_ff, "Q"), out_hops, "uo_out[7]", e)[0] for e in (0, 1))
        tin = max(in_r, in_f)
        spec = tin + ckq + out
        full = tin - c_s + c_m + ckq + out
        print(f"| {corner} | {in_r:.3f} | {in_f:.3f} | {abs(in_r - in_f):.3f} | {c_s:.3f} | {c_m:.3f} | "
              f"{ckq:.3f} | {out:.3f} | {spec:.3f} | {full:.3f} |")
    print("\nAll values in ns, inside the user macro only (no pads, TT muxes or board).")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
