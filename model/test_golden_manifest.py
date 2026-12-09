# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Golden manifest check (ISA compatibility) as a pytest, plus a self-test of its diagnostics.

    cd model && python3 -m pytest -q test_golden_manifest.py
"""
import importlib.util
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_spec = importlib.util.spec_from_file_location(
    "check_golden", os.path.join(ROOT, "verif", "golden", "check_golden.py"))
cg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cg)


def _actual():
    return cg.canonical(ROOT, cg.load_asm(ROOT))


def test_programs_match_golden_manifest():
    header, golden = cg.parse_manifest(os.path.join(ROOT, "verif", "golden", "programs.manifest"))
    errors = cg.compare(golden, _actual())
    assert not errors, "\n".join(errors)
    assert header["sha256"] == cg.digest(cg.lines_of(golden))


def test_diagnostics_name_first_differing_word():
    actual = _actual()
    meta, words, labels = actual["uart_rx.asm"]
    golden = dict(actual)
    bad = list(words)
    bad[8] ^= 0x0080                                   # 'in null' (src 3) -> src 7
    golden["uart_rx.asm"] = (meta, bad, {})
    errors = cg.compare(golden, actual)
    assert len(errors) == 1
    e = errors[0]
    assert e.startswith("uart_rx.asm: word 8 (label 'good')")
    assert "'in ?7, 8'" in e and "'in null, 8'" in e and "1 of 10 words differ" in e


if __name__ == "__main__":
    test_programs_match_golden_manifest()
    test_diagnostics_name_first_differing_word()
    print("golden manifest tests passed")
