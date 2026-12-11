# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Mutation testing: inject one small bug at a time into the RTL and check that the test
suites notice it.

    python3 verif/mutation/mutate.py --list            # show the mutant sites
    python3 verif/mutation/mutate.py -j 2              # run (results in results.json)
    python3 verif/mutation/mutate.py --report          # summary table
    python3 verif/mutation/mutate.py --changed baseline-step0 -j 2
        every site on lines of pe_engine.v / pe_core.v added or changed since the given git
        ref (results in results_changed.json; stage 1 adds the global-register and
        pin-ownership tests)

Each mutant changes one operator or constant on one line of src/pe_engine.v, pe_core.v or
pe_host_spi.v. Engine and core mutants run the lockstep suite (verif/, RTL compared with the
model every cycle); host-port mutants run the full-chip suite over SPI (test/). A mutant is
"killed" when a test fails or the simulation hangs, "survived" when everything passes, and
"invalid" when it does not compile. Stage 1 runs a fast subset of the lockstep suite;
survivors are re-run with the whole suite and 40 random seeds, then against the formal
proofs (verif/formal); what still survives is classified by hand in survivors.md.
"""
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "src")
WORK = os.environ.get("MUT_WORK", "/tmp/protoemu_mut")
RESULTS = os.path.join(HERE, "results.json")
CHANGED_REF = None                    # set by --changed
FILES = {"pe_engine.v": 150, "pe_core.v": 25, "pe_host_spi.v": 25}   # sample size per file

SWAPS = [(" == ", " != "), (" != ", " == "), (" && ", " || "), (" || ", " && "),
         (" + ", " - "), (" - ", " + "), (" < ", " <= "), (" >= ", " > "), (" > ", " >= "),
         ("1'b1", "1'b0"), ("1'b0", "1'b1"), ("~", ""), (" & ", " | "), (" | ", " & "),
         (" ^ ", " | ")]
# Stage-1 subset of verif/test_core.py (stage 2 runs every test with 40 random seeds)
FAST_TESTS = ["test_random_lockstep", "test_flags_and_debug", "test_i2c_controller",
              "test_spi_modes_with_cs", "test_usb_ls_tx", "test_can", "test_fifo_edge_cases",
              "test_linecode_usb_hdlc_manchester", "test_linecode_can_destuff",
              "test_onewire_read_rom", "test_crc8_smbus"]
CHANGED_TESTS = ["test_global_regs_reset_flags_levels", "test_global_flag_priority",
                 "test_global_bad_cmd", "test_global_err_w1c_and_push_drop",
                 "test_random_global", "test_pin_scenarios", "test_random_pins",
                 "test_exec_step_enabled_bad_cmd"]


def changed_lines(fname):
    """1-based line numbers of fname (current) added or changed since CHANGED_REF."""
    out = subprocess.run(["git", "-C", ROOT, "diff", "-U0", CHANGED_REF, "--", "src/" + fname],
                         capture_output=True, text=True, check=True).stdout
    keep = set()
    for m in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", out, re.M):
        start, n = int(m.group(1)), int(m.group(2) or 1)
        keep.update(range(start, start + n))
    return keep
CONST = re.compile(r"(\d+)'d(\d+)")


def sites(fname):
    """All (line_no, col, old, new) mutation sites of a file, in code (not comments)."""
    out = []
    with open(os.path.join(SRC, fname)) as fh:
        lines = fh.read().split("\n")
    in_block_comment = False
    for ln, line in enumerate(lines):
        code = line
        if in_block_comment:
            if "*/" in code:
                in_block_comment = False
            continue
        if code.strip().startswith("/*"):
            in_block_comment = "*/" not in code
            continue
        code = code.split("//")[0]
        s = code.strip()
        if not s or s.startswith(("input", "output", "module", "`", "parameter", "localparam",
                                  "function", "endfunction", "integer", "reg ", "wire [",
                                  "/*", "*")) and "=" not in s:
            continue
        if s.startswith(("reg ", "wire ")) and "=" not in s:
            continue
        if "<= 20'h0" in s or "lint_" in s:
            continue
        for old, new in SWAPS:
            start = 0
            while True:
                i = code.find(old, start)
                if i < 0:
                    break
                if old == "~" and code[i + 1:i + 2] in ("&", "|", "^"):
                    start = i + 1
                    continue
                if old in (" < ", " > ") and ("<=" in code[i:i + 3] or ">=" in code[i:i + 3]):
                    start = i + 1
                    continue
                out.append((ln, i, old, new))
                start = i + len(old)
        for m in CONST.finditer(code):
            w, v = int(m.group(1)), int(m.group(2))
            nv = v + 1 if v + 1 < (1 << w) else v - 1
            out.append((ln, m.start(), m.group(0), "%d'd%d" % (w, nv)))
    return out, lines


def plan():
    rng = random.Random(2026)
    muts = []
    for f, n in FILES.items():
        s, _ = sites(f)
        if CHANGED_REF:                      # every site on a changed line, no sampling
            if f == "pe_host_spi.v":
                continue
            keep = changed_lines(f)
            s = [x for x in s if x[0] + 1 in keep]
            n = len(s)
        pick = sorted(rng.sample(range(len(s)), min(n, len(s))))
        for k in pick:
            ln, col, old, new = s[k]
            muts.append({"id": "%s:%d:%d" % (f, ln + 1, col), "file": f, "line": ln + 1,
                         "col": col, "old": old, "new": new, "sites_total": len(s)})
    return muts


def make_src(m, d):
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(SRC):
        if f.endswith(".v"):
            shutil.copy(os.path.join(SRC, f), d)
    path = os.path.join(d, m["file"])
    with open(path) as fh:
        lines = fh.read().split("\n")
    ln = lines[m["line"] - 1]
    assert ln[m["col"]:m["col"] + len(m["old"])] == m["old"], m
    lines[m["line"] - 1] = ln[:m["col"]] + m["new"] + ln[m["col"] + len(m["old"]):]
    with open(path, "w") as fh:
        fh.write("\n".join(lines))
    return lines[m["line"] - 1].strip()


def run_suite(m, d, seeds, timeout):
    build = os.path.join(d, "build")
    if m["file"] == "pe_host_spi.v":
        cwd = os.path.join(ROOT, "test")
        cmd = ["make", "-s", "SRC_DIR=" + d, "SIM_BUILD=" + build]
    else:
        cwd = os.path.join(ROOT, "verif")
        cmd = ["make", "-s", "SRC_DIR=" + d,
               "SIM_BUILD=" + build, "N=3", "SEEDS=%d" % seeds, "CYCLES=2000",
               "COCOTB_RESULTS_FILE=" + os.path.join(d, "results.xml")]
        if seeds < 40:                       # stage 1: fast subset; stage 2: whole suite
            cmd.append("TESTCASE=" + ",".join(
                (["test_random_lockstep", "test_flags_and_debug"] + CHANGED_TESTS)
                if CHANGED_REF else FAST_TESTS))
    env = dict(os.environ, COCOTB_RESULTS_FILE=os.path.join(d, "results.xml"), PWD=cwd)
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env,
                           cwd=cwd)
    except subprocess.TimeoutExpired:
        return "killed", "timeout (hang)", time.time() - t0
    out = p.stdout + p.stderr
    if "error" in out.lower() and "TESTS=" not in out:
        return "invalid", "does not compile", time.time() - t0
    mt = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+)", out)
    if not mt:
        return "killed", "simulation aborted", time.time() - t0
    if int(mt.group(3)) > 0:
        failed = re.findall(r"(test_\w+)\s+FAIL", out)
        return "killed", "failed: " + ",".join(sorted(set(failed))[:3]), time.time() - t0
    return "survived", "all tests pass", time.time() - t0


def run_one(m, seeds=6, timeout=150):
    if CHANGED_REF:
        timeout = max(timeout, 900)          # larger stage-1 subset
    d = os.path.join(WORK, re.sub(r"[^\w]", "_", m["id"]) + "_s%d" % seeds)
    shutil.rmtree(d, ignore_errors=True)
    m["mutated_line"] = make_src(m, d)
    status, why, secs = run_suite(m, d, seeds, timeout)
    shutil.rmtree(d, ignore_errors=True)
    return dict(m, status=status, detail=why, seconds=round(secs, 1), seeds=seeds)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("-j", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--changed", metavar="GIT_REF")
    a = ap.parse_args()
    global CHANGED_REF, RESULTS
    if a.changed:
        CHANGED_REF = a.changed
        RESULTS = os.path.join(HERE, "results_changed.json")
    muts = plan()
    if a.limit:
        muts = muts[:a.limit]
    if a.list:
        for m in muts:
            print(m["id"], repr(m["old"]), "->", repr(m["new"]))
        print(len(muts), "mutants")
        return
    if a.report:
        report()
        return
    done = {}
    if os.path.exists(RESULTS):
        done = {r["id"]: r for r in json.load(open(RESULTS))}
    todo = [m for m in muts if m["id"] not in done]
    print("%d mutants, %d to run" % (len(muts), len(todo)), flush=True)

    def save():
        with open(RESULTS, "w") as fh:
            json.dump(sorted(done.values(), key=lambda r: r["id"]), fh, indent=1)

    with ThreadPoolExecutor(a.j) as ex:
        for fut in as_completed([ex.submit(run_one, m) for m in todo]):
            r = fut.result()
            done[r["id"]] = r
            print("%-30s %-8s %s" % (r["id"], r["status"], r["detail"]), flush=True)
            save()
    # second stage: survivors with more random seeds
    surv = [r for r in done.values() if r["status"] == "survived" and r["seeds"] < 40
            and r["file"] != "pe_host_spi.v"]
    with ThreadPoolExecutor(a.j) as ex:
        for fut in as_completed([ex.submit(run_one, m, 40, 600) for m in surv]):
            r = fut.result()
            done[r["id"]] = r
            print("%-30s %-8s %s (40 seeds)" % (r["id"], r["status"], r["detail"]), flush=True)
            save()
    # third check: do the formal proofs catch the remaining survivors?
    for r in [x for x in done.values() if x["status"] == "survived" and "formal" not in x]:
        d = os.path.join(WORK, "formal_" + re.sub(r"[^\w]", "_", r["id"]))
        shutil.rmtree(d, ignore_errors=True)
        make_src(r, d)
        p = subprocess.run(["bash", os.path.join(ROOT, "verif", "formal", "run_formal.sh")],
                           capture_output=True, text=True, timeout=3600,
                           env=dict(os.environ, SRC=d, OUT=os.path.join(d, "fb")))
        r["formal"] = "fails" if p.returncode else "passes"
        if p.returncode:
            r["status"], r["detail"] = "killed", "formal proof fails: " + " ".join(
                ln.split()[1] for ln in p.stdout.splitlines() if ln.startswith("FAIL"))
        print("%-30s formal %s" % (r["id"], r["formal"]), flush=True)
        shutil.rmtree(d, ignore_errors=True)
        save()
    report()


def report():
    rs = json.load(open(RESULTS))
    print("\n| File | Mutants | Killed | Survived | Invalid |")
    print("|---|---|---|---|---|")
    tot = [0, 0, 0, 0]
    for f in FILES:
        r = [x for x in rs if x["file"] == f]
        c = [len(r)] + [sum(x["status"] == s for x in r) for s in ("killed", "survived", "invalid")]
        tot = [a + b for a, b in zip(tot, c)]
        print("| %s | %d | %d | %d | %d |" % ((f,) + tuple(c)))
    print("| **total** | %d | %d | %d | %d |" % tuple(tot))
    valid = tot[1] + tot[2]
    if valid:
        print("\nKill rate (valid mutants): %.1f %%" % (100.0 * tot[1] / valid))
    for x in rs:
        if x["status"] == "survived":
            print("SURVIVED %s  %s" % (x["id"], x.get("mutated_line", "")))


if __name__ == "__main__":
    sys.exit(main())
