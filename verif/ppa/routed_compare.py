# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Compare two LibreLane runs (routed STA + design-rule violations) on equal metrics.

    python3 verif/ppa/routed_compare.py <ref_dir> <new_dir> <ref_nl.v> <new_nl.v> [out.md]

<ref_dir>/<new_dir> hold, from each GDS_logs artifact: metrics.json, resolved.json and the
'*-openroad-stapostpnr' folder (from runs/wokwi/). The netlists are runs/wokwi/final/nl/*.nl.v.

Violations (max slew / cap / fanout, from checks.rpt) are reported by placed-instance pins,
whose names differ between runs. Each violating pin is mapped to a logical identity:
follow its net back through buffers/inverters to the root; if the root net has an RTL name
(register output or port), or its whole input cone comes from one named signal, that name is
the identity, otherwise the identity is the pair (named registers/ports feeding the root,
named registers/ports fed by it). Identities found
in both runs are 'unchanged', only in the new run 'new', only in the reference 'fixed'.
Unnamed combinational nets are matched by that signature, which is approximate when
synthesis restructures the logic.
"""
import collections
import glob
import json
import os
import re
import sys

CORNERS = ("nom_fast_1p32V_m40C", "nom_slow_1p08V_125C", "nom_typ_1p20V_25C")
ALIAS = {f"h_status[{8 + i}]": f"u_core.g_eng[{i}].u_eng.irq" for i in range(4)}
DBG = [("pc", 0, 5), ("x", 5, 16), ("y", 21, 16), ("osr", 37, 16), ("isr", 53, 16),
       ("osr_cnt", 69, 5), ("isr_cnt", 74, 5), ("delay", 79, 5), ("crc", 84, 16),
       ("crc_on", 100, 1), ("tx_cnt", 101, 3), ("rx_cnt", 104, 3), ("crc_val", 107, 16)]


def named(n):
    return not re.match(r"^(_\d+_|net\d+|clknet_.*|ANTENNA.*|1'b[01])$", n)


def pretty(n):
    m = re.match(r"u_core\.dbg_flat\[(\d+)\]", n or "")
    if m:
        e, o = divmod(int(m.group(1)), 128)
        for f, lsb, w in DBG:
            if lsb <= o < lsb + w:
                return f"eng{e}.{f}[{o - lsb}]"
    return n


class Netlist:
    OUT = {"X", "Y", "Q", "Q_N", "L_HI", "L_LO"}

    def __init__(self, fn):
        txt = open(fn).read()
        body = txt[txt.index(");", txt.index("module ")) + 2:]
        self.inst, self.drv, self.ld = {}, {}, collections.defaultdict(list)
        for s in body.split(";"):
            m = re.match(r"^\s*(sg13\w+)\s+(\\\S+|\S+)\s*\((.*)\)\s*$", s, re.S)
            if not m:
                continue
            name = m.group(2).lstrip("\\")
            pins = {p: n.strip().lstrip("\\") for p, n in
                    re.findall(r"\.(\w+)\s*\(\s*(\\\S+\s|[^()\s]+)\s*\)", m.group(3))}
            self.inst[name] = (m.group(1), pins)
            for p, n in pins.items():
                (self.drv.__setitem__(n, (name, p)) if p in self.OUT else self.ld[n].append((name, p)))

    def flop_q(self, i):
        return ALIAS.get(self.inst[i][1].get("Q"), self.inst[i][1].get("Q")) if i in self.inst else i

    def flops(self):
        return {self.flop_q(i) for i, (c, _) in self.inst.items() if "dfr" in c}

    def root(self, net):
        for _ in range(64):
            if net not in self.drv or named(net):
                break
            cell, pins = self.inst[self.drv[net][0]]
            if not re.search(r"_(buf|dlygate|inv)_", cell) or "A" not in pins:
                break
            net = pins["A"]
        return net

    def cone(self, net, up, cap=4000):
        out, todo, seen = set(), [net], {net}
        while todo and len(seen) < cap:
            n = todo.pop()
            nxt = []
            if up:
                if n not in self.drv:
                    out.add(n)
                    continue
                cell, pins = self.inst[self.drv[n][0]]
                if "dfr" in cell:
                    out.add(ALIAS.get(n, n))
                    continue
                nxt = [v for k, v in pins.items() if k not in self.OUT]
            else:
                if not self.ld.get(n):
                    out.add(n)
                for i, p in self.ld.get(n, []):
                    cell, pins = self.inst[i]
                    if "dfr" in cell:
                        if p == "D":
                            out.add(self.flop_q(i))
                        continue
                    nxt += [v for k, v in pins.items() if k in self.OUT]
            for v in nxt:
                if v not in seen:
                    seen.add(v)
                    todo.append(v)
        return frozenset(x for x in out if named(x))

    def key(self, pin):
        i, p = pin.split("/")
        r = self.root(self.inst[i][1][p])
        if named(r):
            return ("net", ALIAS.get(r, r))
        up = self.cone(r, True)
        if len(up) == 1:                      # a tree fed by one named signal is that signal
            return ("net", next(iter(up)))
        return ("logic", up, self.cone(r, False))


def show(k):
    if k[0] == "net":
        return f"`{k[1]}`"
    f = lambda s: (", ".join(sorted(s)[:3]) + (f" +{len(s) - 3}" if len(s) > 3 else "")) or "-"  # noqa: E731
    return f"logic [{f(k[1])}] -> [{f(k[2])}]"


def violators(d, corner):
    t = open(glob.glob(f"{d}/*-openroad-stapostpnr/{corner}/checks.rpt")[0]).read()
    res = {}
    for kind, hdr in (("slew", "max slew"), ("cap", "max capacitance"), ("fanout", "max fanout")):
        m = re.search(rf"\n{hdr}\n\n.*?\n-+\n(.*?)(?:\n\nmax |\nFound|\n=====)", t, re.S)
        res[kind] = re.findall(r"^(\S+/\S+)\s", m.group(1), re.M) if m else []
    counts = dict(re.findall(r"max (slew|fanout|cap) violation count (\d+)", t))
    return res, {k: int(v) for k, v in counts.items()}


def worst_path(d, corner, rpt, nl):
    t = open(glob.glob(f"{d}/*-openroad-stapostpnr/{corner}/{rpt}.rpt")[0]).read()
    b = re.split(r"\n(?=Startpoint: )", t)[1]
    g = lambda pat: re.search(pat, b).group(1)  # noqa: E731
    sp, ep = g(r"Startpoint: (\S+)"), g(r"Endpoint: (\S+)")
    return dict(slack=float(g(r"([-\d.]+)\s+slack")), arr=float(g(r"([-\d.]+)\s+data arrival time")),
                req=float(g(r"([-\d.]+)\s+data required time")),
                cells=len(re.findall(r"\(sg13\w+\)", b)), group=g(r"Path Group: (\S+)"),
                sp=pretty(nl.flop_q(sp)), ep=pretty(nl.flop_q(ep)))


def main():
    ref, new, nl_ref, nl_new = sys.argv[1:5]
    out = open(sys.argv[5], "w") if len(sys.argv) > 5 else sys.stdout
    w = lambda s="": print(s, file=out)  # noqa: E731
    nr, nn = Netlist(nl_ref), Netlist(nl_new)
    mr, mn = (json.load(open(f"{d}/metrics.json")) for d in (ref, new))
    rr, rn = (json.load(open(f"{d}/resolved.json")) for d in (ref, new))
    fr, fn = nr.flops(), nn.flops()
    w("## Provenance")
    w()
    w("| | Reference | New |\n|---|---|---|")
    w(f"| LibreLane (resolved.json) | {rr['meta'].get('librelane_version')} | {rn['meta'].get('librelane_version')} |")
    for k in ("DESIGN_NAME", "PDK", "STD_CELL_LIBRARY", "CLOCK_PERIOD", "PL_TARGET_DENSITY_PCT"):
        w(f"| {k} | {rr.get(k)} | {rn.get(k)} |")
    w(f"| Flip-flops (netlist) | {len(fr)} | {len(fn)} |")
    w(f"| Flip-flops only in this run | {', '.join(sorted(fr - fn)) or '-'} | {', '.join(sorted(fn - fr)) or '-'} |")
    w()
    w("## Area")
    w()
    w("| Metric | Reference | New | Delta |\n|---|---|---|---|")
    for k in ("design__instance__count__stdcell", "design__instance__area__stdcell",
              "design__instance__utilization", "design__instance__count__class:sequential_cell",
              "route__wirelength", "antenna_diodes_count", "route__drc_errors",
              "route__antenna_violation__count", "magic__drc_error__count",
              "design__lvs_error__count"):
        a, b = mr.get(k), mn.get(k)
        d = (f"{b - a:+.4g}" if isinstance(a, (int, float)) and isinstance(b, (int, float)) else "")
        w(f"| `{k}` | {a} | {b} | {d} |")
    w()
    w("## Timing (post-route STA)")
    w()
    w("| Corner | Setup WS | Setup TNS | Setup vios | Hold WS | Hold TNS | Hold vios |\n|---|---|---|---|---|---|---|")
    for c in CORNERS:
        row = []
        for k in ("timing__setup__ws", "timing__setup__tns", "timing__setup_vio__count",
                  "timing__hold__ws", "timing__hold__tns", "timing__hold_vio__count"):
            a, b = mr.get(f"{k}__corner:{c}"), mn.get(f"{k}__corner:{c}")
            fmt = (lambda x: f"{x:+.4f}") if "ws" in k or "tns" in k else (lambda x: f"{x}")
            row.append(f"{fmt(a)} -> {fmt(b)}" if a is not None and b is not None else f"{a} -> {b}")
        w(f"| {c} | " + " | ".join(row) + " |")
    w()
    w("Worst path per corner (start -> end by RTL register / port name):")
    w()
    w("| Check | Corner | Run | Slack | Arrival | Required | Cells | Start -> end |\n|---|---|---|---|---|---|---|---|")
    for kind, rpt in (("setup", "max"), ("hold", "min")):
        for c in CORNERS:
            for tag, d, nl in (("ref", ref, nr), ("new", new, nn)):
                p = worst_path(d, c, rpt, nl)
                w(f"| {kind} | {c} | {tag} | {p['slack']:+.4f} | {p['arr']:.3f} | {p['req']:.3f} | "
                  f"{p['cells']} | `{p['sp']}` -> `{p['ep']}` |")
    w()
    w("## Design-rule violations (max slew / cap / fanout)")
    w()
    w("| Corner | Check | Pins ref -> new | Logical nets ref -> new | Unchanged | New | Fixed | New touching new-only flops |")
    w("|---|---|---|---|---|---|---|---|")
    detail = {}
    for c in CORNERS:
        (vr, cr), (vn, cn) = violators(ref, c), violators(new, c)
        for kind in ("cap", "slew", "fanout"):
            assert len(vr[kind]) == cr.get(kind, len(vr[kind])) and len(vn[kind]) == cn.get(kind, len(vn[kind]))
            kr = collections.Counter(nr.key(p) for p in vr[kind])
            kn = collections.Counter(nn.key(p) for p in vn[kind])
            newk = [k for k in kn if k not in kr]
            fixed = [k for k in kr if k not in kn]
            same = [k for k in kn if k in kr]
            only_new = fn - fr
            touch = [k for k in newk if (k[0] == "net" and k[1] in only_new) or
                     (k[0] == "logic" and (k[1] | k[2]) & only_new)]
            w(f"| {c} | {kind} | {len(vr[kind])} -> {len(vn[kind])} | {len(kr)} -> {len(kn)} | "
              f"{len(same)} | {len(newk)} | {len(fixed)} | {len(touch)} |")
            detail[(c, kind)] = (same, newk, fixed, touch, kr, kn)
    for c in CORNERS:
        w()
        w(f"### {c}")
        for kind in ("cap", "slew", "fanout"):
            same, newk, fixed, touch, kr, kn = detail[(c, kind)]
            w()
            w(f"**max {kind}**")
            w()
            for label, ks, cnt in (("unchanged", same, kn), ("new", newk, kn), ("fixed", fixed, kr)):
                if ks:
                    w(f"- {label} ({len(ks)}):")
                    for k in sorted(ks, key=lambda k: -cnt[k]):
                        w(f"  - {show(k)} ({cnt[k]} pins){' **touches new-only flops**' if k in touch else ''}")


if __name__ == "__main__":
    main()
