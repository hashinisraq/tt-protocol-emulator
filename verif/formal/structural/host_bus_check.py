# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Structural host-bus check (G3): the pe_core host interface is fed only by registers of
pe_host_spi, and the raw SPI pins never reach the core through combinational logic.

    python3 verif/formal/structural/host_bus_check.py [routed_netlist.nl.v]

A. Elaborated RTL (yosys: hierarchy, proc, opt; not flattened):
   A1 in the top module every bit of u_core.{h_valid,h_cmd,h_eng,h_addr,h_data,h_abort} has
      exactly one driver, the matching u_spi output port, and nothing else drives those nets;
   A2 in pe_host_spi every bit of those output ports is the Q output of a flip-flop cell
      (no logic between the register and the port).
B. Flattened gate netlists: from each SPI pin ui_in[0..2], follow the nets forward through
   every combinational cell; every endpoint must be the D input of a flip-flop of the
   pe_host_spi input synchronizers (sck_s[0], cs_s[0], mosi_s[0]) and no primary output may
   be reached. Run on
   B1 a generic-gate synthesis of the current RTL (yosys synth -flatten), and
   B2 the routed netlist of a GDS run (sg13cmos5l cells), if given.
Exit status 0 only if every check passes.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HB_SRC", os.path.join(HERE, "..", "..", "..", "src"))
TOP = "tt_um_hashinisraq_protoemu"
BUS = {"h_valid": "h_valid", "h_cmd": "h_cmd", "h_eng": "h_eng", "h_addr": "h_addr",
       "h_data": "h_data", "h_abort": "spi_abort"}          # core port -> spi port
SYNC = {"ui_in[0]": "u_spi.sck_s[0]", "ui_in[1]": "u_spi.cs_s[0]", "ui_in[2]": "u_spi.mosi_s[0]"}
fails = []


def short(names, k=3):
    names = sorted(names)
    return str(names[:k])[:-1] + (f", ... +{len(names) - k}]" if len(names) > k else "]")


def check(cond, msg):
    print(("PASS  " if cond else "FAIL  ") + msg)
    if not cond:
        fails.append(msg)


def yosys_json(script):
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        out = os.path.join(d, "n.json")
        srcs = " ".join(os.path.join(SRC, f) for f in ("project.v", "pe_host_spi.v",
                                                         "pe_core.v", "pe_engine.v"))
        subprocess.run(["yosys", "-q", "-p", f"read_verilog {srcs}; {script}; write_json {out}"],
                       check=True, cwd=d)
        return json.load(open(out))


def is_ff(t):
    return bool(re.match(r"^\$_?(s|a|)dff|^\$_?(s|a|)dffe|^\$_(S|A)?DFF|^\$_DFFE|^\$_SDFF|^\$_ALDFF|^\$aldff", t))


# ---------------- A: elaborated, hierarchical ----------------
def part_a():
    j = yosys_json(f"hierarchy -top {TOP}; proc; opt; opt_clean")
    top = j["modules"][TOP]
    cells = top["cells"]
    core = next(c for n, c in cells.items() if c["type"].endswith("pe_core") or "pe_core" in c["type"])
    spi = next(c for n, c in cells.items() if "pe_host_spi" in c["type"])
    drivers = {}                                             # bit -> list of (cell, port)
    for n, c in cells.items():
        for p, bits in c["connections"].items():
            if c.get("port_directions", {}).get(p) == "output":
                for b in bits:
                    drivers.setdefault(b, []).append((n, p))
    for p, d in top["ports"].items():
        if d["direction"] == "input":
            for b in d["bits"]:
                drivers.setdefault(b, []).append(("<port>", p))
    ok = True
    for cp, sp in BUS.items():
        for k, b in enumerate(core["connections"][cp]):
            want = spi["connections"][sp][k]
            dr = drivers.get(b, [])
            if not (b == want and len(dr) == 1 and dr[0][1] == sp and "pe_host_spi" in cells[dr[0][0]]["type"]):
                ok = False
                print(f"      u_core.{cp}[{k}] drivers: {dr}")
    nbits = sum(len(core["connections"][p]) for p in BUS)
    check(ok, f"A1 top: all {nbits} host-bus bits of u_core driven only by the u_spi outputs")

    spim = next(m for n, m in j["modules"].items() if "pe_host_spi" in n)
    ffq = {}
    for n, c in spim["cells"].items():
        if is_ff(c["type"]):
            q = c["connections"].get("Q", [])
            for b in q:
                ffq[b] = (n, c["type"])
    ok, types = True, set()
    for sp in BUS.values():
        for k, b in enumerate(spim["ports"][sp]["bits"]):
            if b in ffq:
                types.add(ffq[b][1])
            else:
                ok = False
                print(f"      pe_host_spi.{sp}[{k}] is not a flip-flop Q")
    check(ok, f"A2 pe_host_spi: every host-bus output bit is a flip-flop Q ({', '.join(sorted(types))})")


# ---------------- B: flattened gate netlists ----------------
def forward(start_nets, loads, is_seq, outputs, out_nets):
    """BFS from nets through combinational cells; returns sequential endpoints and outputs hit."""
    seen, todo, ends, outs = set(start_nets), list(start_nets), set(), set()
    while todo:
        n = todo.pop()
        if n in out_nets:
            outs.add(out_nets[n])
        for cell, pin in loads.get(n, []):
            if is_seq(cell):
                ends.add((cell, pin))
                continue
            for o in outputs(cell):
                if o not in seen:
                    seen.add(o)
                    todo.append(o)
    return ends, outs


def part_b1():
    j = yosys_json(f"synth -flatten -top {TOP}")
    m = j["modules"][TOP]
    names = {}
    for n, d in m["netnames"].items():
        for k, b in enumerate(d["bits"]):
            names.setdefault(b, f"{n}[{k}]" if len(d["bits"]) > 1 else n)
    loads, outs_of, typ = {}, {}, {}
    for n, c in m["cells"].items():
        typ[n] = c["type"]
        for p, bits in c["connections"].items():
            if c["port_directions"][p] == "input":
                for b in bits:
                    loads.setdefault(b, []).append((n, p))
            else:
                outs_of.setdefault(n, []).extend(bits)
    out_nets = {b: f"{p}[{k}]" for p, d in m["ports"].items() if d["direction"] == "output"
                for k, b in enumerate(d["bits"])}
    for pin, sync in SYNC.items():
        port, k = pin.split("[")
        b = m["ports"][port]["bits"][int(k[:-1])]
        ends, outs = forward([b], loads, lambda c: is_ff(typ[c]), lambda c: outs_of.get(c, []), out_nets)
        qs = {names.get(m["cells"][c]["connections"]["Q"][0], "?") for c, p in ends}
        good = not outs and all(p == "D" for _, p in ends) and qs == {sync}
        check(good,
              f"B1 synth: {pin} reaches only the D input of {short(qs)} (endpoints {len(ends)}, outputs {short(outs)})")


def part_b2(nl):
    sys.path.insert(0, os.path.join(HERE, "..", "..", "ppa"))
    from routed_compare import Netlist
    N = Netlist(nl)
    seq = {i for i, (c, _) in N.inst.items() if "dfr" in c or "dff" in c or "lat" in c}
    outs_of = {i: [n for p, n in pins.items() if p in N.OUT] for i, (c, pins) in N.inst.items()}
    out_nets = {f"uo_out[{k}]": f"uo_out[{k}]" for k in range(8)}
    out_nets.update({f"uio_out[{k}]": f"uio_out[{k}]" for k in range(8)})
    out_nets.update({f"uio_oe[{k}]": f"uio_oe[{k}]" for k in range(8)})
    for pin, sync in SYNC.items():
        ends, outs = forward([pin], N.ld, lambda c: c in seq, lambda c: outs_of.get(c, []), out_nets)
        qs = {N.inst[c][1].get("Q") for c, p in ends}
        good = not outs and all(p == "D" for _, p in ends) and qs == {sync}
        check(good, f"B2 routed: {pin} reaches only the D input of {short(qs)} "
                    f"(endpoints {len(ends)}, outputs {short(outs)})")


if __name__ == "__main__":
    part_a()
    part_b1()
    if len(sys.argv) > 1:
        part_b2(sys.argv[1])
    print("structural host-bus check:", "PASS" if not fails else f"FAIL ({len(fails)})")
    sys.exit(1 if fails else 0)
