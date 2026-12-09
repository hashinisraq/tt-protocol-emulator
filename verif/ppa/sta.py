# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Minimal gate-level STA for relative comparisons (no wires, no placement).

    python sta.py <netlist.json> <liberty> <period_ns> [npaths]

Liberty NLDM tables (cell delay and output transition vs input transition and load),
load = sum of fanout input-pin capacitances. Rise/fall and unateness are merged
pessimistically (max). Start points: flop CLK->Q arcs and primary inputs (0 ns, 50 ps slew).
End points: flop data pins (setup from the liberty constraint at the arriving slew) and
primary outputs. Prints the worst paths with their cells and nets.
"""
import json
import sys
from bisect import bisect_left
from collections import defaultdict

from liberty.parser import parse_liberty


def interp1(xs, x):
    i = min(max(bisect_left(xs, x), 1), len(xs) - 1)
    x0, x1 = xs[i - 1], xs[i]
    return i, (x - x0) / (x1 - x0) if x1 != x0 else 0.0


class Table:
    def __init__(self, grp):
        self.i1 = [float(v) for v in grp["index_1"][0].value.split(",")] if "index_1" in grp else [0.0]
        self.i2 = ([float(v) for v in grp["index_2"][0].value.split(",")]
                   if "index_2" in grp else None)
        vals = grp["values"]
        rows = [[float(v) for v in str(r.value if hasattr(r, "value") else r).split(",")] for r in vals]
        self.v = rows

    def __call__(self, a, b=0.0):
        if len(self.i1) == 1 and self.i2 is None:
            return self.v[0][0]
        i, t = interp1(self.i1, a)
        if self.i2 is None:
            row = self.v[0] if len(self.v) == 1 else [r[0] for r in self.v]
            return row[i - 1] + t * (row[i] - row[i - 1])
        j, u = interp1(self.i2, b)
        q00, q01 = self.v[i - 1][j - 1], self.v[i - 1][j]
        q10, q11 = self.v[i][j - 1], self.v[i][j]
        return (q00 * (1 - t) * (1 - u) + q01 * (1 - t) * u + q10 * t * (1 - u) + q11 * t * u)


def load_lib(path):
    lib = parse_liberty(open(path).read())
    cells = {}
    for c in lib.get_groups("cell"):
        name = str(c.args[0]).strip('"')
        pins, arcs, setup, seq = {}, [], {}, False
        if c.get_groups("ff"):
            seq = True
        for p in c.get_groups("pin"):
            pn = str(p.args[0]).strip('"')
            pins[pn] = (str(p["direction"]).strip('"'), float(p["capacitance"]) if "capacitance" in p else 0.0)
            for t in p.get_groups("timing"):
                rel = str(t["related_pin"]).strip('"')
                ttype = str(t["timing_type"]).strip('"') if "timing_type" in t else "combinational"
                if ttype in ("combinational", "combinational_rise", "combinational_fall", "rising_edge"):
                    d = [Table(g) for k in ("cell_rise", "cell_fall") for g in t.get_groups(k)]
                    s = [Table(g) for k in ("rise_transition", "fall_transition") for g in t.get_groups(k)]
                    if d:
                        arcs.append((rel, pn, ttype, d, s))
                elif ttype == "setup_rising":
                    setup[pn] = [Table(g) for k in ("rise_constraint", "fall_constraint")
                                 for g in t.get_groups(k)]
        cells[name] = dict(pins=pins, arcs=arcs, setup=setup, seq=seq)
    return cells


DBG = [("pc", 0, 5), ("x", 5, 16), ("y", 21, 16), ("osr", 37, 16), ("isr", 53, 16),
       ("osr_cnt", 69, 5), ("isr_cnt", 74, 5), ("delay", 79, 5), ("crc", 84, 16),
       ("crc_on", 100, 1), ("tx_cnt", 101, 3), ("rx_cnt", 104, 3), ("crc_val", 107, 16)]


def pretty(n):
    import re
    m = re.match(r"u_core\.dbg_flat\[(\d+)\]", n)
    if m:
        k = int(m.group(1)); e, o = divmod(k, 128)
        for f, lsb, w in DBG:
            if lsb <= o < lsb + w:
                return f"eng{e}.{f}[{o - lsb}]"
    m = re.match(r"\$\\u_core\.g_eng\[(\d)\]\.u_eng\.imem\$rdreg\[0\]\$q\[(\d+)\]", n)
    if m:
        return f"eng{m.group(1)}.pc[{m.group(2)}]"
    return n


def main():
    nl, libp, period = sys.argv[1], sys.argv[2], float(sys.argv[3])
    npaths = int(sys.argv[4]) if len(sys.argv) > 4 else 5
    lib = load_lib(libp)
    mods = json.load(open(nl))["modules"]
    mod = mods[next(k for k in mods if k.startswith("tt_um_"))]
    names, rank = {}, {}
    def score(n):                     # prefer real register names over aliases and temporaries
        return (n.startswith("$") and "rdreg" not in n, "dbg_flat" in n or n.endswith(".flags"),
                len(n))
    for n, info in mod["netnames"].items():
        bits = info["bits"]
        for k, b in enumerate(bits):
            if isinstance(b, int):
                sc = score(n)
                if b not in rank or sc < rank[b]:
                    rank[b] = sc
                    names[b] = f"{n}[{k}]" if len(bits) > 1 else n
    drivers, sinks, load = {}, defaultdict(list), defaultdict(float)
    insts = mod["cells"]
    for iname, ci in insts.items():
        cl = lib.get(ci["type"])
        if cl is None:
            continue
        for pn, bits in ci["connections"].items():
            dirn, cap = cl["pins"].get(pn, ("input", 0.0))
            for b in bits:
                if not isinstance(b, int):
                    continue
                if dirn == "output":
                    drivers[b] = (iname, pn)
                else:
                    sinks[b].append((iname, pn))
                    load[b] += cap
    arr, slew, prev = {}, {}, {}
    for pname, p in mod["ports"].items():
        if p["direction"] == "input":
            for b in p["bits"]:
                if isinstance(b, int):
                    arr[b], slew[b], prev[b] = 0.0, 0.05, None

    def eval_arcs(iname, ci, cl, launch_only):
        conn = ci["connections"]
        out = []
        for rel, pn, ttype, d, s in cl["arcs"]:
            if (ttype == "rising_edge") != launch_only:
                continue
            ob = conn.get(pn, [None])[0]
            ib = conn.get(rel, [None])[0]
            if not isinstance(ob, int):
                continue
            if launch_only:
                a_in, s_in = 0.0, 0.05                      # ideal clock
            else:
                if not isinstance(ib, int) or ib not in arr:
                    return None
                a_in, s_in = arr[ib], slew[ib]
            ld = load[ob]
            dl = max(t(s_in, ld) for t in d)
            sl = max(t(s_in, ld) for t in s) if s else s_in
            out.append((ob, a_in + dl, sl, ib if not launch_only else None, iname))
        return out

    def commit(res):
        for ob, a, sl, ib, iname in res:
            if ob not in arr or a > arr[ob]:
                arr[ob], slew[ob], prev[ob] = a, max(sl, slew.get(ob, 0.0)), (ib, iname)

    for iname, ci in insts.items():                         # launch: flop CLK->Q
        cl = lib.get(ci["type"])
        if cl and cl["seq"]:
            commit(eval_arcs(iname, ci, cl, True))
    pending = {i for i, ci in insts.items() if ci["type"] in lib and not lib[ci["type"]]["seq"]}
    progress = True
    while pending and progress:                             # topological relaxation
        progress = False
        for iname in list(pending):
            ci = insts[iname]
            cl = lib[ci["type"]]
            ins = [b for pn, bits in ci["connections"].items()
                   if cl["pins"].get(pn, ("input", 0))[0] == "input" for b in bits if isinstance(b, int)]
            if all(b in arr for b in ins):
                res = eval_arcs(iname, ci, cl, False)
                if res is not None:
                    commit(res)
                pending.discard(iname)
                progress = True
    ends = []
    for iname, ci in insts.items():
        cl = lib.get(ci["type"])
        if cl and cl["seq"]:
            for pn, tabs in cl["setup"].items():
                b = ci["connections"].get(pn, [None])[0]
                if isinstance(b, int) and b in arr:
                    su = max(t(slew[b], 0.05) for t in tabs)
                    q = ci["connections"].get("Q", [None])[0]
                    ends.append((period - arr[b] - su, b, f"reg {pretty(names.get(q, iname))}", su))
    for pname, p in mod["ports"].items():
        if p["direction"] == "output":
            for k, b in enumerate(p["bits"]):
                if isinstance(b, int) and b in arr:
                    ends.append((period - arr[b], b, f"port {pname}[{k}]", 0.0))
    ends.sort()
    print(f"unresolved cells: {len(pending)}; endpoints: {len(ends)}")
    for slack, b, ep, su in ends[:npaths]:
        path, x, start = [], b, "input"
        while x is not None and prev.get(x) is not None:
            ib, iname = prev[x]
            path.append(insts[iname]['type'].replace('sg13cmos5l_', ''))
            if ib is None:
                start = f"reg {pretty(names.get(x, str(x)))}"
            x = ib
        if x is not None and prev.get(x, 0) is None and start == "input":
            start = f"input {names.get(x, x)}"
        print(f"slack {slack:7.3f} ns  arrival {arr[b]:6.3f}  setup {su:5.3f}  depth {len(path):3d}"
              f"  {start}  ->  {ep}")


if __name__ == "__main__":
    main()
