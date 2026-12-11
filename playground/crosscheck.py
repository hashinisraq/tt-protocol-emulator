# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Cross-check the JavaScript model (playground/emu.js) against the Python golden model
(model/sim.py): the same scenarios run on both, and every clock's results must match.

  * N random scenarios (programs from programs/ and random instruction words, random config,
    random pins, random host pushes / pops): pins and host reads.
  * N // 3 random host-command scenarios through Chip.cycle: every host command incl.
    WR_GLB / RD_GLB at any address, invalid commands and engines, SPI aborts: pins, read
    data, ERR and FLAGS every cycle.
  * directed host-command scenarios: valid accesses, invalid addresses, W1C, each error,
    and every pin-ownership scenario of model/test_pin_ownership.py (op for op).
  Compared every clock: pins, read data, ERR, PIN_CONFLICT, FLAGS (cycle mode); pins,
  read data, PIN_CONFLICT (random mode).

    python3 playground/crosscheck.py [N]"""
import glob
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
from asm import assemble  # noqa: E402
from sim import (Chip, WR_IMEM, WR_CFG, WR_TXF, RD_RXF, RD_STATUS, CTRL, EXEC,  # noqa: E402
                 STEP, RD_DBG, WR_GLB, RD_GLB, N_CFG_REGS)

PROGS = sorted(glob.glob(os.path.join(HERE, "..", "programs", "*.asm")))


def scenario(seed):
    rng = random.Random(seed)
    sc = {"engines": [], "ops": [], "cycles": rng.choice([300, 800, 1500])}
    for e in range(3):
        if rng.random() < 0.6:
            p = assemble(open(rng.choice(PROGS)).read())
            words = p.words + [rng.getrandbits(16) for _ in range(32 - len(p.words))]
        else:
            words = [rng.getrandbits(16) for _ in range(32)]
        regs = [rng.getrandbits(16) for _ in range(N_CFG_REGS)]
        regs[0] = rng.choice([1, 1, 2, 3])
        sc["engines"].append({"imem": words, "regs": regs})
    sc["enable"] = rng.getrandbits(3) | 1
    pins = uio = 0
    for c in range(sc["cycles"]):
        if rng.random() < 0.3:
            pins = rng.getrandbits(5)
        if rng.random() < 0.3:
            uio = rng.getrandbits(8)
        op = None
        r = rng.random()
        if r < 0.2:
            op = ["push", rng.randrange(3), rng.getrandbits(16)]
        elif r < 0.35:
            op = ["pop", rng.randrange(3), 0]
        sc["ops"].append([pins << 3, uio, op])
    return sc


def host_scenario(seed):
    """Random programs + random host commands of every kind, through Chip.cycle."""
    rng = random.Random(10_000 + seed)
    sc = scenario(seed)
    sc["mode"] = "cycle"
    ops = []
    for ui, uio, _ in sc["ops"]:
        r, e = rng.random(), (rng.randrange(3) if rng.random() < 0.9 else rng.randrange(3, 16))
        op = None
        if r < 0.12:
            op = [WR_TXF, e, 0, rng.getrandbits(16)]
        elif r < 0.22:
            op = [RD_RXF, e, 0, 0]
        elif r < 0.32:
            op = [RD_GLB, 0, rng.getrandbits(8), 0]
        elif r < 0.40:
            op = [WR_GLB, 0, rng.choice([2, 3, 4, 4, 5, rng.getrandbits(8)]), rng.getrandbits(16)]
        elif r < 0.42:
            op = [rng.randrange(12, 16), e, rng.getrandbits(8), rng.getrandbits(16)]
        elif r < 0.45:
            op = [RD_DBG, e, rng.getrandbits(8), 0]
        elif r < 0.46:
            op = [RD_STATUS, 0, 0, 0]
        elif r < 0.47:
            op = [WR_CFG, e, rng.choice([11, 12, 15, 17, 27]), rng.getrandbits(16)]
        elif r < 0.475:
            op = [CTRL, 0, 0, (rng.getrandbits(3) << 8) | (rng.getrandbits(3) << 4) | rng.getrandbits(3)]
        elif r < 0.49:
            op = [rng.choice([EXEC, STEP]), e, 0, rng.getrandbits(16)]
        ops.append([ui, uio, op, rng.random() < 0.01])
    sc["ops"] = ops
    return sc


def directed_scenarios():
    """Hand-written host-command sequences (same intent as model/test_global_regs.py)."""
    def prog(src):
        return assemble(src).words + [0] * (32 - len(assemble(src).words))

    def eng(src=".wrap_target\n nop\n.wrap", **regs):
        p = assemble(src)
        r = [1] + [0] * (N_CFG_REGS - 1)
        r[11] = 0x7FFF                               # ALLOW reset value
        r[6] = p.wrap_bottom | (p.wrap_top << 5)
        for k, v in regs.items():
            r[k] = v
        return {"imem": prog(src), "regs": r}

    def sc(name, engines, enable, ops):
        return {"name": name, "mode": "cycle", "engines": engines, "enable": enable,
                "cycles": len(ops), "ops": [[0, 0, op, ab] for op, ab in ops]}

    idle = [(None, False)]
    valid = ([([WR_GLB, 0, 2, 0x1A5], False), ([RD_GLB, 0, 2, 0], False), ([RD_GLB, 0, 3, 0], False),
              ([WR_GLB, 0, 3, 0x81], False), ([RD_DBG, 0, 6, 0], False)]
             + [([WR_TXF, 1, 0, i], False) for i in range(4)]
             + [([RD_GLB, 0, 8, 0], False), ([RD_GLB, 0, 9, 0], False), ([RD_GLB, 0, 4, 0], False)]
             + [([RD_GLB, 0, a, 0], False) for a in range(10)])
    bad_ops = [[12, 0, 0, 0], [15, 0, 0, 0], [WR_CFG, 3, 0, 1], [RD_RXF, 7, 0, 0], [EXEC, 15, 0, 0],
               [WR_CFG, 0, 12, 1], [WR_CFG, 0, 15, 1], [RD_DBG, 0, 9, 0], [RD_DBG, 0, 15, 0],
               [RD_GLB, 0, 10, 0], [WR_GLB, 0, 15, 0], [WR_GLB, 0, 0, 1], [WR_GLB, 0, 8, 1],
               [WR_GLB, 0, 9, 1], [0, 9, 0, 0], [RD_STATUS, 9, 0, 0], [CTRL, 9, 0, 0],
               [WR_CFG, 0, 11, 1], [RD_DBG, 0, 7, 0], [RD_DBG, 0, 8, 0], [WR_GLB, 0, 1, 3],
               [WR_CFG, 0, 17, 0x55]]
    invalid = []
    for op in bad_ops:
        invalid += [(op, False), ([RD_GLB, 0, 4, 0], False), ([WR_GLB, 0, 4, 0xFFFF], False)]
    drop = (eng(".wrap_target\n push noblock\n.wrap"))
    w1c = (idle * 10 + [([WR_GLB, 0, 4, 1 << 8], False), ([RD_GLB, 0, 4, 0], False),
                        ([CTRL, 0, 0, 0b0010000], False), ([WR_GLB, 0, 4, 0xFFFF], False),
                        ([RD_GLB, 0, 4, 0], False)])
    slow_drop = eng(".wrap_target\n push noblock\n.wrap")
    slow_drop["regs"][0] = 8
    restart = idle * 60 + sum(([([CTRL, 0, 0, 0b0010001], False)] + idle * k for k in range(1, 12)), [])
    errors = ([([WR_TXF, 2, 0, i], False) for i in range(5)] + [([RD_RXF, 1, 0, 0], False)]
              + [(None, True), ([RD_STATUS, 0, 0, 0], False), ([RD_GLB, 0, 4, 0], False),
                 ([CTRL, 0, 0, 0b001], False), ([STEP, 0, 0, 0], False), ([EXEC, 0, 0, 0xA042], False),
                 ([EXEC, 1, 0, 0xC025], False), ([RD_DBG, 1, 1, 0], False), ([RD_GLB, 0, 4, 0], False),
                 ([WR_GLB, 0, 4, 0xFFFF], False), ([RD_STATUS, 0, 0, 0], False)])
    flagrace = (idle * 3 + [([WR_GLB, 0, 3, 0x08], False), ([WR_GLB, 0, 2, 0x18], False)] + idle * 2)
    pin = []
    import test_pin_ownership as T

    class Rec(Chip):
        def __init__(self, n):
            super().__init__(n)
            self.ops = []

        def cycle(self, ui_in=0, uio_in=0, op=None, spi_abort=False):
            self.ops.append(op)
            return super().cycle(ui_in, uio_in, op, spi_abort)

    blank = {"imem": [0] * 32, "regs": [1] + [0] * (N_CFG_REGS - 2) + [0x7FFF]}
    for name in sorted(n for n in dir(T) if n.startswith("test_")):
        rec, orig = [], T.Chip
        T.Chip = lambda n, rec=rec: rec.append(Rec(n)) or rec[-1]       # noqa: E731
        try:
            getattr(T, name)()
        finally:
            T.Chip = orig
        pin.append(sc("pins: " + name, [blank, blank, blank], 0,
                      [(list(op) if op else None, False) for op in rec[0].ops]))
    return pin + [sc("valid accesses", [eng(), eng(), eng()], 0, valid),
            sc("invalid addresses and commands", [eng(), eng(), eng()], 0, invalid),
            sc("ERR W1C, event wins", [drop, eng(), eng()], 1, w1c),
            sc("PUSH_DROP vs restart", [slow_drop, eng(), eng()], 1, restart),
            sc("error generation", [eng(), eng(), eng()], 0, errors),
            sc("flag priority", [eng(".wrap_target\n flag set 3\n.wrap"),
                                 eng(".wrap_target\n flag clr 3\n.wrap"), eng()], 0b011, flagrace)]


def run_python(sc):
    chip = Chip(3)
    for i, e in enumerate(sc["engines"]):
        chip.eng[i].imem = list(e["imem"])
        chip.eng[i].regs = list(e["regs"])
    chip.enable(sc["enable"], restart=7)
    trace = []
    if sc.get("mode") == "cycle":
        for ui, uio, op, ab in sc["ops"]:
            out, rd = chip.cycle(ui, uio, tuple(op) if op else None, spi_abort=ab)
            trace.append(list(out) + [rd, chip.err, chip.pin_conflict, chip.flags_q])
        return trace
    for ui, uio, op in sc["ops"]:
        rd = None
        if op and op[0] == "push":
            chip.host(WR_TXF, op[1], 0, op[2])
        elif op and op[0] == "pop":
            rd = chip.host(RD_RXF, op[1])
        trace.append(list(chip.step(ui, uio)) + [rd, chip.pin_conflict])
    return trace


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    scs = ([scenario(s) for s in range(n)] + [host_scenario(s) for s in range(max(1, n // 3))]
           + directed_scenarios())
    path = os.path.join(HERE, "crosscheck_scenarios.json")
    with open(path, "w") as fh:
        json.dump(scs, fh)
    p = subprocess.run(["node", os.path.join(HERE, "crosscheck_run.js"), path],
                       capture_output=True, text=True)
    os.remove(path)
    if p.returncode:
        print(p.stderr)
        return 1
    js = json.loads(p.stdout)
    bad = 0
    for i, sc in enumerate(scs):
        py = run_python(sc)
        if py != js[i]:
            c = next(k for k in range(len(py)) if py[k] != js[i][k])
            print("MISMATCH scenario %d (%s) cycle %d: python %s js %s"
                  % (i, sc.get("name", sc.get("mode", "random")), c, py[c], js[i][c]))
            bad += 1
    cycles = sum(len(sc["ops"]) for sc in scs)
    nh = sum(1 for sc in scs if sc.get("mode") == "cycle")
    print("%d scenarios (%d random, %d with host commands), %d cycles, %d mismatches"
          % (len(scs), len(scs) - nh, nh, cycles, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
