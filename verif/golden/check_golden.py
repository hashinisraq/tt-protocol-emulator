#!/usr/bin/env python3
# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Golden manifest of every assembled program in programs/.

Guards ISA compatibility: any change to the assembler or the encodings that alters the
machine words of an existing program fails here, with the first differing word of each
program, both words disassembled, and the nearest label.

    python3 -I verif/golden/check_golden.py              # check (exit 1 on any mismatch)
    python3 -I verif/golden/check_golden.py --update     # rewrite the manifest (separate commit!)
    python3 -I verif/golden/check_golden.py --print      # print the canonical text

Canonical format (one line per program, files sorted by name, '\\n' line ends):
    <file> <wrap_bottom> <wrap_top> <side_count> <side_opt> <side_pindir> <word> <word> ...
words are 4-digit lowercase hex. The sha256 covers the canonical lines only (not the
'#' header lines), so it does not change when the header is regenerated.
"""
import argparse
import datetime
import glob
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Frozen decode tables (ISA as of the golden commit). Deliberately NOT imported from
# model/asm.py, so a broken assembler cannot also corrupt the diagnostics. Extend them in
# the same commit that adds a new encoding.
OPS = ("jmp", "wait", "in", "out", "pushpull", "mov", "set", "sys")
JMP_COND = {0: "", 1: "!x", 2: "x--", 3: "!y", 4: "y--", 5: "x!=y", 6: "pin", 7: "!osre"}
WAIT_SRC = {0: "pin", 1: "gpio", 2: "flag"}
IN_SRC = {0: "pins", 1: "x", 2: "y", 3: "null", 4: "isr", 5: "osr", 6: "crc"}
OUT_DST = {0: "pins", 1: "x", 2: "y", 3: "null", 4: "pindirs", 5: "pc", 6: "isr"}
MOV_DST = {0: "pins", 1: "x", 2: "y", 3: "pindirs", 4: "crc", 5: "pc", 6: "isr", 7: "osr"}
MOV_SRC = {0: "pins", 1: "x", 2: "y", 3: "null", 4: "status", 5: "isr", 6: "osr", 7: "crc"}
SET_DST = {0: "pins", 1: "x", 2: "y", 4: "pindirs"}
SYS_SUB = {0: "flag set", 1: "flag clr", 2: "crc reset", 3: "crc on", 4: "crc off",
           5: "irq", 6: "lc reset"}
DEFAULT_ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
META = ("wrap_bottom", "wrap_top", "side_count", "side_opt", "side_pindir")


def load_asm(root):
    sys.path.insert(0, os.path.join(root, "model"))
    import asm                                            # noqa: E402  (repo-local module)
    return asm


def canonical(root, asm):
    """{file: (meta tuple, [words], labels)} for every programs/*.asm."""
    out = {}
    for f in sorted(glob.glob(os.path.join(root, "programs", "*.asm"))):
        with open(f) as fh:
            p = asm.assemble(fh.read())
        meta = tuple(getattr(p, k) for k in META)
        out[os.path.basename(f)] = (meta, list(p.words), dict(p.labels))
    return out


def lines_of(progs):
    return [" ".join([name, *map(str, meta), *(f"{w:04x}" for w in words)])
            for name, (meta, words, _) in sorted(progs.items())]


def digest(lines):
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def parse_manifest(path):
    progs, header = {}, {}
    with open(path) as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if not line:
                continue
            if line.startswith("#"):
                if ":" in line:
                    k, v = line[1:].split(":", 1)
                    header[k.strip()] = v.strip()
                continue
            t = line.split()
            progs[t[0]] = (tuple(int(x) for x in t[1:6]), [int(x, 16) for x in t[6:]], {})
    return header, progs


def disasm(w):
    """Readable form of one word (body only; delay/side-set shown as the raw sd field)."""
    op, sd, a = w >> 13, (w >> 8) & 0x1F, w & 0xFF
    g = lambda tbl, v: tbl.get(v, f"?{v}")                  # noqa: E731
    n = (a & 0x1F) or 16
    if op == 0:
        c = g(JMP_COND, a >> 5)
        s = f"jmp {c + ', ' if c else ''}{a & 0x1F}"
    elif op == 1:
        src = (a >> 5) & 3
        s = f"wait {a >> 7} {g(WAIT_SRC, src)} {a & (7 if src == 2 else 31)}"
    elif op == 2:
        s = f"in {g(IN_SRC, a >> 5)}, {n}"
    elif op == 3:
        s = f"out {g(OUT_DST, a >> 5)}, {n}"
    elif op == 4:
        mn = "pull" if a >> 7 else "push"
        opts = (["ifempty" if a >> 7 else "iffull"] if a & 0x40 else []) + \
               (["block"] if a & 0x20 else ["noblock"])
        s = " ".join([mn, *opts]) + (f" (reserved bits 0x{a & 0x1F:02x})" if a & 0x1F else "")
    elif op == 5:
        pre = {0: "", 1: "~", 2: "::"}.get((a >> 3) & 3, "?")
        s = f"mov {g(MOV_DST, a >> 5)}, {pre}{g(MOV_SRC, a & 7)}"
    elif op == 6:
        s = f"set {g(SET_DST, a >> 5)}, {a & 0x1F}"
    else:
        s = f"{g(SYS_SUB, a >> 5)} {a & 0x1F}"
    return s + (f"  sd=0x{sd:02x}" if sd else "")


def where(labels, idx):
    best = None
    for name, i in labels.items():
        if i <= idx and (best is None or i > best[1]):
            best = (name, i)
    if best is None:
        return f"word {idx}"
    off = idx - best[1]
    return f"word {idx} (label '{best[0]}'{'+' + str(off) if off else ''})"


def compare(golden, actual):
    errors = []
    for name in sorted(set(golden) - set(actual)):
        errors.append(f"{name}: in the manifest but not in programs/ (missing program)")
    for name in sorted(set(actual) - set(golden)):
        errors.append(f"{name}: in programs/ but not in the manifest (new program: "
                      f"add it with --update in a separate commit)")
    for name in sorted(set(golden) & set(actual)):
        gmeta, gw, _ = golden[name]
        ameta, aw, labels = actual[name]
        for k, g, a in zip(META, gmeta, ameta):
            if g != a:
                errors.append(f"{name}: {k} expected {g}, got {a}")
        if len(gw) != len(aw):
            errors.append(f"{name}: word count expected {len(gw)}, got {len(aw)}")
        diffs = [i for i in range(min(len(gw), len(aw))) if gw[i] != aw[i]]
        if diffs:
            i = diffs[0]
            errors.append(
                f"{name}: {where(labels, i)}: expected 0x{gw[i]:04x} '{disasm(gw[i])}', "
                f"got 0x{aw[i]:04x} '{disasm(aw[i])}'; "
                f"{len(diffs)} of {min(len(gw), len(aw))} words differ")
    return errors


def git_head(root):
    try:
        return subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--root", default=DEFAULT_ROOT, help="repository root (default: this checkout)")
    ap.add_argument("--manifest", default=os.path.join(HERE, "programs.manifest"))
    ap.add_argument("--update", action="store_true", help="rewrite manifest + sha256 file")
    ap.add_argument("--print", action="store_true", help="print canonical text and exit")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    asm = load_asm(root)
    actual = canonical(root, asm)
    lines = lines_of(actual)
    h = digest(lines)
    nwords = sum(len(w) for _, w, _ in actual.values())

    if args.print:
        print("\n".join(lines))
        return 0

    if args.update:
        with open(os.path.join(root, "model", "asm.py"), "rb") as fh:
            asm_sha = hashlib.sha256(fh.read()).hexdigest()
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        hdr = ["# golden manifest of assembled programs (see verif/golden/check_golden.py)",
               f"# commit: {git_head(root)}",
               f"# asm_sha256: {asm_sha}",
               f"# generated_utc: {now}",
               f"# programs: {len(actual)}",
               f"# words: {nwords}",
               f"# sha256: {h}"]
        with open(args.manifest, "w") as fh:
            fh.write("\n".join(hdr + lines) + "\n")
        with open(os.path.splitext(args.manifest)[0] + ".sha256", "w") as fh:
            fh.write(f"{h}  canonical program lines of {os.path.basename(args.manifest)}\n")
        print(f"manifest written: {len(actual)} programs, {nwords} words, sha256 {h}")
        return 0

    header, golden = parse_manifest(args.manifest)
    gh = digest(lines_of(golden))
    errors = compare(golden, actual)
    if header.get("sha256") and header["sha256"] != gh:
        errors.append(f"manifest file is internally inconsistent: header sha256 "
                      f"{header['sha256']} but its program lines hash to {gh}")
    if errors:
        print(f"GOLDEN MISMATCH ({len(errors)} problem(s)):")
        for e in errors:
            print("  " + e)
        print(f"  expected sha256 {gh}")
        print(f"  actual   sha256 {h}")
        return 1
    print(f"golden OK: {len(actual)} programs, {nwords} words, sha256 {h}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
