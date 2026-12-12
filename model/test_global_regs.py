# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Model tests for the global register block (WR_GLB / RD_GLB), ERR, BAD_CMD and status
bit 12 (docs/isa.md section 9). The same scenarios run against the RTL in
verif/test_core.py (test_global_*), cycle by cycle.

    cd model && python3 test_global_regs.py      (or python3 -m pytest -q)
"""
import sys

from asm import assemble
from sim import (Chip, WR_CFG, WR_TXF, RD_RXF, RD_STATUS, CTRL, EXEC, STEP, RD_DBG,
                 WR_GLB, RD_GLB, G_TS, G_TS_DIV, G_FLAGS_SET, G_FLAGS_CLR, G_ERR,
                 G_PIN_CONFLICT, G_IRQ, G_IRQ_CFG, G_TX_LEVEL, G_RX_LEVEL,
                 ERR_TXF_OVF, ERR_SPI_ABORT, ERR_RXF_UDF, ERR_BAD_CMD, ERR_PUSH_DROP)

N = 3
BAD = 1 << ERR_BAD_CMD


def run(chip, op=None, n=1, **kw):
    r = None
    for _ in range(n):
        _, r = chip.cycle(op=op, **kw)
        op = None
    return r


def rd(chip, addr):
    return run(chip, (RD_GLB, 0, addr, 0))


def clear_err(chip):
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))
    assert rd(chip, G_ERR) == 0


def start(chip, eng, src, **fields):
    p = assemble(src)
    chip.load(eng, p, **fields)
    run(chip, (CTRL, 0, 0, (1 << (4 + eng)) | (1 << eng)))


def test_reset_values_and_reserved():
    chip = Chip(N)
    for a in range(10):
        assert rd(chip, a) == 0, a
    assert chip.err == 0
    for a in (G_TS_DIV, G_PIN_CONFLICT, G_IRQ, G_IRQ_CFG):        # not implemented yet, or W1C
        run(chip, (WR_GLB, 0, a, 0xFFFF))                         # write ignored, no error
        assert rd(chip, a) == 0
    assert chip.err == 0


def test_flags_w1s_w1c_and_readback():
    chip = Chip(N)
    run(chip, (WR_GLB, 0, G_FLAGS_SET, 0x1A5))                    # only bits 7:0 count
    assert chip.flags_q == 0xA5
    assert rd(chip, G_FLAGS_SET) == 0xA5 and rd(chip, G_FLAGS_CLR) == 0xA5
    assert run(chip, (RD_DBG, 0, 6, 0)) == 0xA5
    run(chip, (WR_GLB, 0, G_FLAGS_CLR, 0x81))
    assert chip.flags_q == 0x24
    assert chip.err == 0


def test_flag_priority_engine_beats_host():
    chip = Chip(N)
    start(chip, 0, ".wrap_target\n flag set 3\n.wrap")            # sets flag 3 every cycle
    run(chip, n=3)
    assert chip.flags_q & 0x08
    run(chip, (WR_GLB, 0, G_FLAGS_CLR, 0x08))                     # host clear, same cycle as set
    assert chip.flags_q & 0x08, "engine set must win over host W1C"
    chip = Chip(N)
    start(chip, 1, ".wrap_target\n flag clr 3\n.wrap")
    run(chip, n=3)
    run(chip, (WR_GLB, 0, G_FLAGS_SET, 0x08))
    assert not chip.flags_q & 0x08, "engine clear must win over host W1S"
    run(chip, (WR_GLB, 0, G_FLAGS_SET, 0x10))                     # untouched flag: host applies
    assert chip.flags_q & 0x10


def test_txf_overflow_and_levels():
    chip = Chip(N)
    for i in range(4):
        run(chip, (WR_TXF, 1, 0, i))
    assert chip.err == 0
    assert rd(chip, G_TX_LEVEL) == 4 << 4
    run(chip, (WR_TXF, 1, 0, 99))
    assert chip.err == 1 << (ERR_TXF_OVF + 1)
    assert list(chip.eng[1].txf) == [0, 1, 2, 3]
    assert run(chip, (RD_STATUS, 0, 0, 0)) & (1 << 12)


def test_rxf_underflow():
    chip = Chip(N)
    assert run(chip, (RD_RXF, 2, 0, 0)) == 0
    assert chip.err == 1 << (ERR_RXF_UDF + 2)


def test_bad_commands():
    chip = Chip(N)
    ops = [(12, 0, 0, 0), (15, 0, 0, 0),                          # invalid commands
           (WR_CFG, 3, 0, 1), (RD_RXF, 7, 0, 0), (EXEC, 15, 0, 0),  # no such engine
           (WR_CFG, 0, 12, 1), (WR_CFG, 0, 15, 1),                # bad config address
           (RD_DBG, 0, 9, 0), (RD_DBG, 0, 15, 0),
           (RD_GLB, 0, 10, 0), (WR_GLB, 0, 15, 0),                # reserved global address
           (WR_GLB, 0, G_TS, 1), (WR_GLB, 0, G_TX_LEVEL, 1), (WR_GLB, 0, G_RX_LEVEL, 1)]
    for op in ops:
        clear_err(chip)
        run(chip, op)
        assert chip.err == BAD, op
    clear_err(chip)
    for op in [(0, 9, 0, 0), (RD_STATUS, 9, 0, 0), (CTRL, 9, 0, 0), (WR_CFG, 0, 11, 1),
               (RD_DBG, 0, 7, 0), (RD_DBG, 0, 8, 0), (WR_GLB, 0, G_TS_DIV, 3)]:
        run(chip, op)
        assert chip.err == 0, op                                  # legal (or not yet used)


def test_exec_step_while_enabled_is_bad():
    chip = Chip(N)
    run(chip, (CTRL, 0, 0, 0b001))
    run(chip, (STEP, 0, 0, 0))
    assert chip.err == BAD
    clear_err(chip)
    run(chip, (EXEC, 1, 0, 0xA042))                               # engine 1 is disabled: legal
    assert chip.err == 0


def test_exec_enabled_keeps_tick_grid():
    """With and without an illegal EXEC to the running engine: the cycles in which the divider
    reaches terminal count are identical (phase unchanged); an EXEC on a terminal-count cycle
    consumes that ordinary tick (the program falls one tick behind), on any other cycle it
    does not."""
    prog = ".wrap_target\n set x, 1\n set x, 2\n set x, 3\n.wrap"
    seen = set()
    for div, frac, exec_at in ((3, 0, 8), (3, 0, 7), (2, 0, 9), (2, 0, 10), (2, 128, 11),
                               (2, 128, 12)):                      # (CLKDIV int, frac, EXEC cycle)
        runs = []
        for with_exec in (False, True):
            chip = Chip(N)
            start(chip, 0, prog, clkdiv_int=div, clkdiv_frac=frac)
            e = chip.eng[0]
            grid, xs = [], []
            for c in range(40):
                tc = e.acc + 256 >= e.clkdiv                      # terminal count this cycle
                grid.append(tc)
                run(chip, (EXEC, 0, 0, 0xA042) if (with_exec and c == exec_at) else None)  # nop
                xs.append(e.pc)
            runs.append((grid, xs, tc))
        (g0, pc0, _), (g1, pc1, _) = runs
        assert g0 == g1, "divider phase must not change"
        consumed = g0[exec_at]
        seen.add(consumed)
        if consumed:
            assert pc1[exec_at] == pc1[exec_at - 1], "the consumed tick issues no program instruction"
            assert pc1[exec_at + 1:] != pc0[exec_at + 1:]
        else:
            assert pc1 == pc0, "an EXEC off the tick grid does not disturb the program"
    assert seen == {True, False}, "both cases (terminal count / not) must be exercised"


def test_exec_step_while_enabled_executes_and_divider_runs():
    """EXEC / STEP to an enabled engine: BAD_CMD, the command still executes, and the engine's
    divider keeps counting (a tick due in that cycle is consumed by the host command)."""
    chip = Chip(N)
    start(chip, 0, ".wrap_target\n nop\n.wrap", clkdiv_int=3)
    e = chip.eng[0]
    for _ in range(7):
        acc0 = e.acc
        run(chip, (EXEC, 0, 0, 0xC025))                           # set x, 5
        assert chip.err == BAD and e.x == 5
        assert e.acc == (acc0 + 256) % (3 * 256), "divider must keep counting"
        clear_err(chip)
        run(chip, (EXEC, 0, 0, 0xC020))                           # set x, 0
    acc0 = e.acc
    run(chip, (STEP, 0, 0, 0))
    assert chip.err == BAD and e.acc == (acc0 + 256) % (3 * 256)


def test_rd_dbg_no_longer_aliases():
    chip = Chip(N)
    run(chip, (EXEC, 0, 0, 0xC025))                               # set x, 5
    assert run(chip, (RD_DBG, 0, 1, 0)) == 5
    assert run(chip, (RD_DBG, 0, 9, 0)) == 0                      # was an alias of X before
    assert run(chip, (RD_DBG, 0, 8, 0)) == 0                      # was an alias of PC before


def test_cfg_address_aliases_low_nibble():
    chip = Chip(N)
    run(chip, (WR_CFG, 0, 17, 0x55))                              # addr[3:0] = 1
    assert chip.eng[0].regs[1] == 0x55 and chip.err == 0


def test_err_w1c_set_wins_and_readonly_bit():
    chip = Chip(N)
    start(chip, 0, ".wrap_target\n push noblock\n.wrap")          # fills RX, then drops each tick
    run(chip, n=10)
    assert chip.err == 1 << ERR_PUSH_DROP
    run(chip, (WR_GLB, 0, G_ERR, 1 << ERR_PUSH_DROP))             # clear in a drop cycle
    assert chip.err == 1 << ERR_PUSH_DROP, "event must win over W1C"
    run(chip, (CTRL, 0, 0, 0))                                    # stop the engine
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))
    assert chip.err == 0
    chip.err = 1 << 11                                            # CONFLICT_ANY is read-only
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))
    assert chip.err == 1 << 11


def next_cycle_ticks(e):
    return e.enabled and e.acc + 256 >= e.clkdiv


def test_push_drop_not_reported_on_restart():
    chip = Chip(N)
    start(chip, 0, ".wrap_target\n push noblock\n.wrap", clkdiv_int=8)   # one tick per 8 clocks
    e = chip.eng[0]
    run(chip, n=60)                                               # RX full, dropping every tick
    while not next_cycle_ticks(e):
        run(chip)
    run(chip)                                                     # a drop tick
    clear_err(chip)                                               # 2 cycles, no tick in them
    while not next_cycle_ticks(e):
        run(chip)
    run(chip, (CTRL, 0, 0, 0b0010001))                            # restart on the drop tick
    assert not chip.err & (1 << ERR_PUSH_DROP)
    assert len(e.rxf) == 0
    while not next_cycle_ticks(e):                                # control: without restart,
        run(chip)                                                 # the same tick does report
    run(chip, n=40)
    assert chip.err & (1 << ERR_PUSH_DROP)


def test_spi_abort_and_status_bit12():
    chip = Chip(N)
    assert not run(chip, (RD_STATUS, 0, 0, 0)) & (1 << 12)
    run(chip, spi_abort=True)
    assert chip.err == 1 << ERR_SPI_ABORT
    assert run(chip, (RD_STATUS, 0, 0, 0)) & (1 << 12)
    clear_err(chip)
    assert not run(chip, (RD_STATUS, 0, 0, 0)) & (1 << 12)


def test_rx_level():
    chip = Chip(N)
    start(chip, 2, " push\n push\n push\n.wrap_target\n jmp 3\n.wrap")
    run(chip, n=8)
    assert rd(chip, G_RX_LEVEL) == 3 << 8


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS  {name}")
            except Exception as ex:                       # noqa: BLE001
                failed += 1
                print(f"FAIL  {name}: {ex!r}")
    sys.exit(1 if failed else 0)
