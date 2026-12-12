# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Gate-level SDF runs of the full-chip tests with a glitch monitor (M2 G4).

All tests of test/test.py run unchanged on the SDF-annotated routed netlist (tb_sdf.v). They
include the pin-handover cases: ALLOW revoke, conflict, PIN_DENIED and release
(test_pin_ownership_via_spi), and three engines driving at once. The last test reports the
glitch monitor: pulses narrower than one clock period on any bit of uo_out / uio_out /
uio_oe, armed at the first release of reset.
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "test"))
from test import *  # noqa: F401,F403,E402  (the full-chip tests, collected here unchanged)

NAMES = [f"uo_out[{k}]" for k in range(8)] + [f"uio_out[{k}]" for k in range(8)] + \
        [f"uio_oe[{k}]" for k in range(8)]


@cocotb.test()
async def test_zz_glitch_report(dut):
    """Glitch report for everything that ran before (last test)."""
    await Timer(1, "ns")
    g, tr = int(dut.glitches.value), int(dut.transitions.value)
    mp = float(dut.min_pulse.value)
    c2o = float(dut.min_c2o.value)
    msg = f"glitch monitor ({os.environ.get('SDF_CORNER') or 'no SDF'}): {tr} output transitions, " \
          f"{g} pulses narrower than one clock, narrowest pulse {mp / 1000:.3f} ns, " \
          f"smallest clk-to-output delay {c2o / 1000:.3f} ns"
    if g:
        fb = int(dut.first_bit.value)
        msg += f"; first on {NAMES[fb]} at {float(dut.first_t.value):.3f} ns, " \
               f"width {float(dut.first_w.value) / 1000:.3f} ns"
    dut._log.info(msg)
    with open(os.environ.get("GLITCH_OUT") or "glitch_report.txt", "a") as f:
        f.write(msg + "\n")
    assert tr > 0, "monitor saw no output activity"
    if os.environ.get("MON_SELFTEST"):
        assert g >= 1 and mp <= 1000.0, "monitor self-test: the injected 1 ns pulse was not seen"
    if os.environ.get("SDF_CORNER"):
        assert c2o > 0, "clk-to-output delay is 0: SDF annotation not in effect"
