# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Summarize a Verilator coverage.dat: points hit / total per file and coverage type.
Toggle points of the debug port (dbg / dbg_flat, an observation bus) are listed apart."""
import re
import sys
from collections import defaultdict

stats = defaultdict(lambda: [0, 0])
missed = defaultdict(list)
for line in open(sys.argv[1], encoding="latin-1"):
    if not line.startswith("C '"):
        continue
    body, count = line[3:].rsplit("' ", 1)
    kv = dict(re.findall(r"\x01(\w+)\x02([^\x01]*)", "\x01" + body.lstrip("\x01")))
    page, fname = kv.get("page", "?"), kv.get("f", "?").split("/")[-1]
    kind = page.split("/")[0].replace("v_", "")
    if kind == "toggle" and re.search(r"\bdbg", kv.get("o", "") + kv.get("h", "")):
        kind = "toggle (debug port)"
    s = stats[(fname, kind)]
    s[1] += 1
    if int(count) > 0:
        s[0] += 1
    elif kind == "line":
        missed[fname].append(int(kv.get("l", 0)))

print("| File | Coverage | Hit | Total | % |")
print("|---|---|---|---|---|")
for (f, k), (h, t) in sorted(stats.items()):
    print("| %s | %s | %d | %d | %.1f |" % (f, k, h, t, 100.0 * h / t if t else 100))
for f, ls in missed.items():
    print("uncovered lines in %s: %s" % (f, sorted(set(ls))))
