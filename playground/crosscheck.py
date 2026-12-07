# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Cross-check the JavaScript model (playground/emu.js) against the Python golden model
(model/sim.py): the same random scenarios (programs from programs/ and random instruction
words, random config, random pins, random host pushes / pops) run on both, and every
clock's pins and every host read must match.     python3 playground/crosscheck.py [N]"""
import glob
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
from asm import assemble  # noqa: E402
from sim import Chip, WR_TXF, RD_RXF, N_CFG_REGS  # noqa: E402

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


def run_python(sc):
    chip = Chip(3)
    for i, e in enumerate(sc["engines"]):
        chip.eng[i].imem = list(e["imem"])
        chip.eng[i].regs = list(e["regs"])
    chip.enable(sc["enable"], restart=7)
    trace = []
    for ui, uio, op in sc["ops"]:
        rd = None
        if op and op[0] == "push":
            chip.host(WR_TXF, op[1], 0, op[2])
        elif op and op[0] == "pop":
            rd = chip.host(RD_RXF, op[1])
        trace.append(list(chip.step(ui, uio)) + [rd])
    return trace


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    scs = [scenario(s) for s in range(n)]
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
            print("MISMATCH scenario %d cycle %d: python %s js %s" % (i, c, py[c], js[i][c]))
            bad += 1
    cycles = sum(sc["cycles"] for sc in scs)
    print("%d scenarios, %d cycles, %d mismatches" % (n, cycles, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
