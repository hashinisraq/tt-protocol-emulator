# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Draw the protocols for the flexibility trial from a public random value, so nobody (the
author included) can choose them. Anyone can re-run the draw.

    python3 verif/flexibility/draw.py <drand randomness hex> [k=3]

The candidate list (candidates.txt) is hashed into the draw, so editing it after the draw
changes the result. See docs/flexibility_trial.md for the round number and the rules."""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def candidates():
    with open(os.path.join(HERE, "candidates.txt")) as fh:
        return [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]


def draw(randomness_hex, k=3):
    names = candidates()
    list_hash = hashlib.sha256("\n".join(names).encode()).hexdigest()
    pool, picked, i = list(range(len(names))), [], 0
    while len(picked) < k:
        h = hashlib.sha256(("%s:%s:%d" % (randomness_hex.lower(), list_hash, i)).encode()).digest()
        picked.append(pool.pop(int.from_bytes(h, "big") % len(pool)))
        i += 1
    return list_hash, [(n + 1, names[n]) for n in picked]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    lh, got = draw(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    print("candidate list sha256:", lh)
    for n, name in got:
        print("  #%d %s" % (n, name))
