#!/usr/bin/env python3
# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Equivalence proofs for every surviving mutant of results_changed.json (verif/mutation).

For each survivor and each N in --n (default 3 4): writes the mutant sources, runs
verif/mutation/equiv.sh on the flattened pe_core (the core's ports are every observable
output: pins, OE, host read data, status, ERR, FLAGS, PIN_CONFLICT, debug bus), keeps the log
in verif/mutation/equiv_logs/<mutant>_N<n>.log and prints a summary table.

    cd verif/mutation && python3 equiv_all.py            # needs yosys (YoWASP or native)
"""
import argparse, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import mutate  # noqa: E402

# nets excluded from name matching (the mutated net only; ports are always compared)
BLACKLIST = {
    "pe_engine.v:305:31": ["flag_idx", "e_flag_idx"],
    "pe_engine.v:305:48": ["flag_val", "e_flag_val"],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, nargs="+", default=[3, 4])
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    rs = json.load(open(os.path.join(HERE, "results_changed.json")))
    surv = [r for r in rs if r["status"] == "survived" and (not a.only or r["id"] in a.only)]
    work = os.path.join(HERE, ".eqwork")
    logs = os.path.join(HERE, "equiv_logs")
    os.makedirs(logs, exist_ok=True)
    gold = os.path.join(work, "gold")
    shutil.rmtree(gold, ignore_errors=True)
    os.makedirs(gold)
    for f in ("pe_core.v", "pe_engine.v"):
        shutil.copy(os.path.join(ROOT, "src", f), gold)
    rows = []
    for r in surv:
        tag = re.sub(r"[^\w]", "_", r["id"])
        for n in a.n:
            d = os.path.join(work, f"{tag}_N{n}")
            shutil.rmtree(d, ignore_errors=True)
            mutate.make_src(r, d)
            env = dict(os.environ, CHP=f"-chparam N {n}")
            bl = []
            for net in BLACKLIST.get(r["id"], []):
                bl += [net] if net.startswith("e_") else [f"g_eng[{g}].u_eng.{net}" for g in range(n)]
            if bl:
                open(os.path.join(d, "bl.txt"), "w").write("\n".join(bl) + "\n")
                env["BL"] = os.path.relpath(os.path.join(d, "bl.txt"), HERE)
            cmd = ["bash", "equiv.sh", "pe_core", os.path.relpath(gold, HERE), os.path.relpath(d, HERE),
                   "pe_core.v", "pe_engine.v"]
            p = subprocess.run(cmd, cwd=HERE, env=env, capture_output=True, text=True)
            log = os.path.join(d, "eq.log")
            full = open(log).read() if os.path.exists(log) else p.stdout + p.stderr
            keep = [ln for ln in full.splitlines() if re.search(
                r"equiv_make|equiv_simple|equiv_induct|equiv_status|\$equiv cells|Proved \d+|"
                r"Unproven|unproven|Equivalence successfully|ERROR|Warning: .*(equiv|blacklist)", ln)]
            def rd(f):
                f = os.path.join(d, f)
                return [x.strip() for x in open(f) if x.strip() and not x.startswith("\n")] if os.path.exists(f) else []
            outs = [x for x in rd("outputs.txt") if x.startswith("eq/")]
            outs_eq = [x for x in rd("outputs_equiv.txt") if x.startswith("eq/")]
            miss = sorted(set(outs) - set(outs_eq))
            txt = "\n".join(keep) + "\n" + f"# output ports of eq: {len(outs)}; driven by a proven $equiv cell: {len(outs_eq)}; not covered: {miss}\n"
            out = os.path.join(logs, f"{tag}_N{n}.log")
            with open(out, "w") as fh:
                fh.write(f"# mutant {r['id']}: {r['old']!r} -> {r['new']!r}\n# N = {n}\n")
                fh.write(f"# command: CHP='-chparam N {n}'" + (f" BL={env['BL']}" if bl else "")
                         + " bash " + " ".join(cmd[1:]) + "\n")
                if bl:
                    fh.write("# blacklist: " + ", ".join(bl) + "\n")
                fh.write(txt)
            m = re.search(r"Found (\d+) \$equiv cells in eq:", txt)
            unl = re.findall(r"Found (\d+) unproven \$equiv cells", txt)
            un = re.match(r"(\d+)", unl[-1]) if unl and "Equivalence successfully proven" not in txt else None
            verdict = "EQUIVALENT" if p.returncode == 0 else "NOT EQUIVALENT" if un else f"ERROR rc={p.returncode}"
            rows.append((r["id"], n, verdict, m.group(1) if m else "-", un.group(1) if un else "0", f"{len(outs_eq)}/{len(outs)}"))
            print(f"{r['id']:22s} N={n}  {verdict:15s} equiv cells {rows[-1][3]:>6s}  unproven {rows[-1][4]}  outputs covered {rows[-1][5]}", flush=True)
    return rows


if __name__ == "__main__":
    main()
