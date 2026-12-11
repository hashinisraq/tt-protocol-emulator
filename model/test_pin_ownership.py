# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Model tests for pin ownership (Step 3a, docs/isa.md section 9.4): ALLOW (cfg 11), release
(CTRL[10:8]), effective ownership, PIN_CONFLICT, ERR.CONFLICT_ANY, ERR.PIN_DENIED and the raw
ownership readback RD_DBG 7 / 8. The same scenarios run against the RTL, cycle by cycle, in
verif/test_core.py (test_pin_scenarios replays every test here op for op, so every
scenario touches the chip only through Chip.cycle).

    cd model && python3 test_pin_ownership.py      (or python3 -m pytest -q)
"""
import os
import sys

from asm import assemble
from sim import (Chip, WR_IMEM, WR_CFG, RD_STATUS, CTRL, EXEC, RD_DBG, WR_GLB, RD_GLB, G_ERR,
                 G_PIN_CONFLICT, ERR_PIN_DENIED, ERR_CONFLICT_ANY, ALLOW_RESET, CFG_FIELDS)

HERE = os.path.dirname(os.path.abspath(__file__))
N = 3
DENIED = lambda e: 1 << (ERR_PIN_DENIED + e)      # noqa: E731
ANY = 1 << ERR_CONFLICT_ANY


def run(chip, op=None, n=1):
    r = None
    for _ in range(n):
        _, r = chip.cycle(op=op)
        op = None
    return r


def word(src):
    return assemble(src).words[0]


def cfg(chip, eng, **fields):
    regs = list(chip.eng[eng].regs)
    for name, v in fields.items():
        r, lsb, w = CFG_FIELDS[name]
        regs[r] = (regs[r] & ~(((1 << w) - 1) << lsb)) | ((v & ((1 << w) - 1)) << lsb)
    for r, v in enumerate(regs):
        if v != chip.eng[eng].regs[r]:
            run(chip, (WR_CFG, eng, r, v))


def drive(chip, eng, pin, val, n=1, dirs=False):
    """Engine eng (disabled) drives n pins from `pin` with `val` through EXEC (SET)."""
    cfg(chip, eng, set_base=pin, set_count=n)
    run(chip, (EXEC, eng, 0, word(f"set {'pindirs' if dirs else 'pins'}, {val}")))


def load(chip, eng, src, **fields):
    p = assemble(src)
    for i, w in enumerate(p.words):
        run(chip, (WR_IMEM, eng, i, w))
    cfg(chip, eng, wrap_bottom=p.wrap_bottom, wrap_top=p.wrap_top, side_count=p.side_count,
        side_opt=p.side_opt, side_pindir=p.side_pindir, **fields)


def allow(chip, eng, mask):
    run(chip, (WR_CFG, eng, 11, mask))


def bit(p):
    return 1 << (p - 5)


def pins(chip):
    uo, uio, oe = chip.outputs()
    return uo | (uio << 7), oe                    # bit k = pin 5 + k; OE bit k = pin 12 + k


def dbg(chip, eng, a):
    return run(chip, (RD_DBG, eng, a, 0))


def glb(chip, a):
    return run(chip, (RD_GLB, 0, a, 0))


def conf(chip):
    """PIN_CONFLICT after one more clock: a conflict caused by state changed at edge t is
    latched at edge t+1 (the condition is computed from registered ownership and ALLOW)."""
    run(chip)
    return glb(chip, G_PIN_CONFLICT)


def clear(chip):
    run(chip, (WR_GLB, 0, G_PIN_CONFLICT, 0xFFFF))
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))


def test_reset_values():
    chip = Chip(N)
    for e in range(N):
        assert chip.eng[e].regs[11] == ALLOW_RESET
        assert dbg(chip, e, 7) == 0 and dbg(chip, e, 8) == 0
    assert glb(chip, G_PIN_CONFLICT) == 0 and chip.err == 0
    run(chip, (WR_CFG, 0, 11, 0xFFFF))                       # bit 15 is not stored
    assert chip.eng[0].regs[11] == 0x7FFF and chip.err == 0


def test_allow_change_alone_sets_no_denied():
    """Revoking / restoring ALLOW only changes effective ownership, never raw state, and
    never sets PIN_DENIED (ChatGPT requirement 1)."""
    chip = Chip(N)
    drive(chip, 0, 7, 1)                                     # engine 0 owns pin 7, value 1
    drive(chip, 1, 7, 0)                                     # engine 1 owns pin 7, value 0
    clear(chip)
    assert pins(chip)[0] & bit(7) == 0                       # engine 1 (higher) wins
    allow(chip, 1, ALLOW_RESET & ~bit(7))                    # revoke engine 1
    assert pins(chip)[0] & bit(7)                            # falls back to engine 0's value
    assert chip.err == 0                                     # no PIN_DENIED
    assert dbg(chip, 1, 7) == bit(7)                         # raw ownership kept
    assert chip.out_val[1][7] == 0
    allow(chip, 0, 0)                                        # nobody effectively owns pin 7
    assert pins(chip)[0] & bit(7) == 0 and chip.err == 0
    allow(chip, 0, ALLOW_RESET)
    allow(chip, 1, ALLOW_RESET)                              # stored value reappears, no drive
    assert pins(chip)[0] & bit(7) == 0
    allow(chip, 1, 0)
    assert pins(chip)[0] & bit(7) and chip.err == 0
    assert dbg(chip, 0, 7) == bit(7) and dbg(chip, 1, 7) == bit(7)


def test_denied_drive():
    """A drive of a pin outside ALLOW sets PIN_DENIED[e] on the drive event; raw state is
    still updated; pins 0..4 are never denied; a later ALLOW grant shows the stored value."""
    chip = Chip(N)
    allow(chip, 2, ALLOW_RESET & ~bit(9))
    drive(chip, 2, 9, 1)
    assert chip.err == DENIED(2)
    assert pins(chip)[0] & bit(9) == 0                       # not effective
    assert dbg(chip, 2, 7) == bit(9) and chip.out_val[2][9] == 1
    run(chip, (WR_GLB, 0, G_ERR, DENIED(2)))
    assert chip.err == 0
    run(chip, n=5)
    assert chip.err == 0                                     # stale ownership: no re-set
    allow(chip, 2, ALLOW_RESET)
    assert pins(chip)[0] & bit(9) and chip.err == 0
    allow(chip, 0, 0)
    drive(chip, 0, 0, 0b11111, n=5)                          # input-only pins 0..4
    assert chip.err == 0
    drive(chip, 0, 18, 0b11, n=2)                            # pins 18, 19
    assert chip.err == DENIED(0)
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))
    assert chip.err == 0


def test_denied_wins_over_clear():
    chip = Chip(N)
    allow(chip, 1, 0)
    load(chip, 1, ".wrap_target\n set pins, 1\n.wrap", set_base=6, set_count=1)
    run(chip, (CTRL, 0, 0, 0b010))                           # drives pin 6 every clock
    run(chip, n=3)
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))                    # drive and W1C in the same cycle
    assert chip.err == DENIED(1)
    run(chip, (CTRL, 0, 0, 0))
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))
    assert chip.err == 0


def test_release_wins_and_clears():
    """Release clears raw value and OE ownership and the stored values on all pins, and wins
    over a drive by the same engine in the same cycle (ChatGPT requirement 2)."""
    chip = Chip(N)
    drive(chip, 1, 12, 0b111, n=3)                           # pins 12..14 value 1
    drive(chip, 1, 12, 0b101, n=3, dirs=True)                # OE on 12, 14
    drive(chip, 1, 6, 1)                                     # uo pin 6
    assert dbg(chip, 1, 7) == bit(12) | bit(13) | bit(14) | bit(6)
    assert dbg(chip, 1, 8) == 0b111                          # all 3 driven: owned
    v, oe = pins(chip)
    assert v & bit(6) and oe == 0b101
    # engine 1 enabled, running "set pins, 1" on pin 6 every clock; release in the same cycle
    load(chip, 1, ".wrap_target\n set pins, 1\n.wrap", set_base=6, set_count=1)
    run(chip, (CTRL, 0, 0, 0b010))
    run(chip, n=2)
    run(chip, (CTRL, 0, 0, (0b010 << 8) | 0b000))           # release + disable, drive same cycle
    assert dbg(chip, 1, 7) == 0 and dbg(chip, 1, 8) == 0
    assert chip.out_val[1] == [0] * 20 and chip.oe_val[1] == [0] * 20
    v, oe = pins(chip)
    assert v == 0 and oe == 0
    run(chip, (CTRL, 0, 0, 0b010))                           # running again: drives again
    run(chip, n=2)
    assert dbg(chip, 1, 7) == bit(6)
    run(chip, (CTRL, 0, 0, (0b010 << 8) | 0b010))            # release while it keeps running
    assert dbg(chip, 1, 7) == 0                              # release won this cycle
    run(chip)
    assert dbg(chip, 1, 7) == bit(6)                         # next drive owns it again
    assert chip.err == 0


def test_release_only_selected_engine_and_restart_keeps():
    chip = Chip(N)
    for e in range(N):
        drive(chip, e, 12 + e, 1)
    run(chip, (CTRL, 0, 0, (0b111 << 4)))                    # restart all: ownership kept
    assert [dbg(chip, e, 7) for e in range(N)] == [bit(12), bit(13), bit(14)]
    run(chip, (CTRL, 0, 0, 0b100 << 8))                      # release engine 2 only
    assert [dbg(chip, e, 7) for e in range(N)] == [bit(12), bit(13), 0]
    assert pins(chip)[0] == bit(12) | bit(13)


def test_value_and_oe_ownership_independent():
    """Value and OE owners resolve independently; different owners are not a conflict;
    OE ownership on output-only pins 5..11 is ignored for conflicts and not reported by
    RD_DBG 8 (ChatGPT requirement 3)."""
    chip = Chip(N)
    drive(chip, 0, 15, 1)                                    # engine 0: value of pin 15
    drive(chip, 2, 15, 1, dirs=True)                         # engine 2: OE of pin 15
    v, oe = pins(chip)
    assert v & bit(15) and oe & (1 << 3)
    assert conf(chip) == 0 and chip.err == 0
    assert dbg(chip, 0, 7) == bit(15) and dbg(chip, 0, 8) == 0
    assert dbg(chip, 2, 7) == 0 and dbg(chip, 2, 8) == 1 << 3
    allow(chip, 2, ALLOW_RESET & ~bit(15))                   # mask only engine 2's OE
    v, oe = pins(chip)
    assert v & bit(15) and oe == 0
    allow(chip, 2, ALLOW_RESET)
    drive(chip, 1, 15, 0, dirs=True)                         # second OE owner: conflict
    assert glb(chip, G_PIN_CONFLICT) == 0                    # latched one clock later
    assert conf(chip) == bit(15)
    assert pins(chip)[1] & (1 << 3)                          # engine 2 (higher) wins OE
    clear(chip)
    assert glb(chip, G_PIN_CONFLICT) == bit(15)              # still present: set again
    run(chip, (CTRL, 0, 0, 0b010 << 8))                      # release engine 1
    clear(chip)
    assert glb(chip, G_PIN_CONFLICT) == 0
    # output-only pins 5..11: two OE owners, one value owner -> no conflict
    drive(chip, 0, 8, 1, dirs=True)
    drive(chip, 1, 8, 1, dirs=True)
    drive(chip, 2, 8, 1)
    assert conf(chip) == 0 and chip.err == 0
    assert dbg(chip, 0, 8) == 0 and dbg(chip, 1, 8) == 0     # pins 5..11 not in RD_DBG 8
    drive(chip, 1, 8, 0)                                     # second value owner: conflict
    assert conf(chip) == bit(8)


def test_raw_readback_vs_effective():
    """RD_DBG 7 / 8 return raw ownership whatever ALLOW is; effective ownership (pins,
    conflicts) follows ALLOW (ChatGPT requirement 4)."""
    chip = Chip(N)
    drive(chip, 0, 12, 0xF, n=4)
    drive(chip, 0, 12, 0x3, n=2, dirs=True)
    drive(chip, 1, 13, 1)
    allow(chip, 0, 0)
    allow(chip, 1, 0)
    assert dbg(chip, 0, 7) == 0xF << 7 and dbg(chip, 0, 8) == 0x3
    assert dbg(chip, 1, 7) == bit(13)
    v, oe = pins(chip)
    assert v == 0 and oe == 0
    assert glb(chip, G_PIN_CONFLICT) == bit(13)              # latched before ALLOW was cleared
    clear(chip)
    assert glb(chip, G_PIN_CONFLICT) == 0 and chip.err == 0  # gone: no effective owners
    allow(chip, 0, bit(14) | bit(12))                        # partial mask
    v, oe = pins(chip)
    assert v == bit(12) | bit(14) and oe == 0b001
    assert dbg(chip, 0, 7) == 0xF << 7 and dbg(chip, 0, 8) == 0x3


def test_conflict_any_and_status():
    chip = Chip(N)
    drive(chip, 0, 5, 1)
    drive(chip, 1, 5, 1)
    assert conf(chip) == bit(5)
    assert glb(chip, G_ERR) == ANY and chip.err == 0         # bit 11 mirrors, not stored
    assert run(chip, (RD_STATUS, 0, 0, 0)) & (1 << 12)
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))                    # bit 11 is read-only
    assert glb(chip, G_ERR) == ANY
    allow(chip, 1, 0)
    run(chip, (WR_GLB, 0, G_PIN_CONFLICT, 0x7FFF))
    assert glb(chip, G_PIN_CONFLICT) == 0 and glb(chip, G_ERR) == 0
    assert not run(chip, (RD_STATUS, 0, 0, 0)) & (1 << 12)


def test_conflict_wins_over_clear_and_w1c_selective():
    chip = Chip(N)
    drive(chip, 0, 16, 0b11, n=2)
    drive(chip, 2, 16, 0b11, n=2)
    assert conf(chip) == bit(16) | bit(17)
    allow(chip, 2, ALLOW_RESET & ~bit(17))                   # pin 17 no longer in conflict
    run(chip, (WR_GLB, 0, G_PIN_CONFLICT, bit(16) | bit(17)))
    assert glb(chip, G_PIN_CONFLICT) == bit(16)              # 16 still present: wins
    allow(chip, 2, ALLOW_RESET)
    run(chip, n=2)
    assert glb(chip, G_PIN_CONFLICT) == bit(16) | bit(17)
    run(chip, (WR_GLB, 0, G_PIN_CONFLICT, 0))                # writing 0 does nothing
    assert glb(chip, G_PIN_CONFLICT) == bit(16) | bit(17)


def until_tick(chip, eng):
    """Idle clocks until engine eng ticks in the next cycle (its divider fires)."""
    e = chip.eng[eng]
    while not (e.enabled and e.acc + 256 >= e.clkdiv):
        run(chip)


def test_denied_by_stalled_side_set():
    """A side-set of a stalled instruction is a drive event: it sets PIN_DENIED on every tick
    the instruction retries, although the instruction itself never completes."""
    chip = Chip(N)
    allow(chip, 0, ALLOW_RESET & ~bit(13))
    load(chip, 0, ".side_set 1\n pull block side 1\n", side_base=13)   # TX FIFO stays empty
    run(chip, (CTRL, 0, 0, 0b001))
    run(chip, n=4)
    assert chip.eng[0].pc == 0 and chip.eng[0].osr_cnt == 16          # stalled, never pulled
    assert chip.err == DENIED(0)
    assert dbg(chip, 0, 7) == bit(13) and chip.out_val[0][13] == 1     # raw state updated
    assert pins(chip)[0] & bit(13) == 0                                # not effective
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))                              # stall retries: set again
    assert chip.err == DENIED(0) and chip.eng[0].pc == 0
    cfg(chip, 0, clkdiv_int=8)                                         # now one retry per 8 clocks
    run(chip, n=8)
    until_tick(chip, 0)
    run(chip)                                                          # the tick cycle
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))                              # a non-tick cycle
    assert chip.err == 0
    until_tick(chip, 0)
    assert chip.err == 0
    run(chip)                                                          # stalled retry: denied
    assert chip.err == DENIED(0) and chip.eng[0].pc == 0


def test_denied_on_restart_cycle():
    """A denied drive in the cycle of a restart of the same engine sets PIN_DENIED; a restart
    in a cycle without a drive sets nothing."""
    chip = Chip(N)
    allow(chip, 1, ALLOW_RESET & ~bit(6))
    load(chip, 1, ".wrap_target\n set pins, 1\n.wrap", set_base=6, set_count=1, clkdiv_int=8)
    run(chip, (CTRL, 0, 0, 0b010))
    until_tick(chip, 1)
    run(chip)                                                          # drive (denied)
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))
    assert chip.err == 0
    run(chip, (CTRL, 0, 0, (0b010 << 4) | 0b010))                      # restart, no tick: no drive
    assert chip.err == 0
    until_tick(chip, 1)
    run(chip, (CTRL, 0, 0, (0b010 << 4) | 0b010))                      # restart on the drive tick
    assert chip.err == DENIED(1), "restart must not suppress PIN_DENIED"
    assert dbg(chip, 1, 7) == bit(6)                                   # restart keeps ownership


def test_denied_on_release_cycle():
    """A denied drive in the cycle of a release of the same engine sets PIN_DENIED, and the
    release still wins: raw value / OE ownership and stored values are all cleared."""
    for src, pin, dirs in ((".wrap_target\n set pins, 1\n.wrap", 6, False),
                           (".wrap_target\n set pindirs, 1\n.wrap", 14, True)):
        chip = Chip(N)
        drive(chip, 2, pin, 1, dirs=dirs)                              # engine 2 owns pin first
        drive(chip, 2, 17, 1)
        drive(chip, 2, 17, 1, dirs=True)
        allow(chip, 2, ALLOW_RESET & ~bit(pin))
        load(chip, 2, src, set_base=pin, set_count=1, clkdiv_int=8)
        run(chip, (CTRL, 0, 0, 0b100))
        until_tick(chip, 2)
        run(chip)
        run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))
        assert chip.err == 0
        until_tick(chip, 2)
        run(chip, (CTRL, 0, 0, (0b100 << 8) | 0b100))                  # release on the drive tick
        assert chip.err == DENIED(2), "release must not suppress PIN_DENIED"
        assert dbg(chip, 2, 7) == 0 and dbg(chip, 2, 8) == 0           # release won
        assert chip.out_val[2] == [0] * 20 and chip.oe_val[2] == [0] * 20
        assert not any(chip.out_own[2]) and not any(chip.oe_own[2])
        v, oe = pins(chip)
        assert v == 0 and oe == 0
        run(chip)                                                      # next drive owns it again
        until_tick(chip, 2)
        run(chip)
        assert (dbg(chip, 2, 8) == 1 << (pin - 12)) if dirs else (dbg(chip, 2, 7) == bit(pin))


def test_allow_grant_creates_conflict_one_cycle_later():
    """Granting ALLOW over existing raw ownership creates a conflict without any drive; it is
    latched one clock after the ALLOW write takes effect, and no PIN_DENIED is set."""
    chip = Chip(N)
    allow(chip, 1, ALLOW_RESET & ~bit(10))
    drive(chip, 0, 10, 1)
    drive(chip, 1, 10, 0)                                              # raw owner, masked
    run(chip, (WR_GLB, 0, G_ERR, 0xFFFF))
    run(chip, n=3)
    assert glb(chip, G_PIN_CONFLICT) == 0 and pins(chip)[0] & bit(10)
    run(chip, (WR_CFG, 1, 11, ALLOW_RESET))                            # edge t: ALLOW granted
    assert pins(chip)[0] & bit(10) == 0                                # engine 1 effective now
    assert glb(chip, G_PIN_CONFLICT) == 0                              # cycle t+1 reads pre-edge
    assert glb(chip, G_PIN_CONFLICT) == bit(10)                        # latched at edge t+1
    assert chip.err == 0                                               # no PIN_DENIED
    assert glb(chip, G_ERR) == ANY


def test_restart_keeps_uart_idle_high():
    """A UART TX line idling high stays high across a restart (no release)."""
    chip = Chip(N)
    with open(os.path.join(HERE, "..", "programs", "uart_tx.asm")) as fh:
        load(chip, 0, fh.read(), out_base=5, out_count=1, side_base=5, out_shr=1, clkdiv_int=4)
    run(chip, (CTRL, 0, 0, 0x11))
    run(chip, n=20)
    assert pins(chip)[0] & bit(5)
    for _ in range(3):
        run(chip, (CTRL, 0, 0, 0x11))
        assert pins(chip)[0] & bit(5)
        run(chip, n=7)
        assert pins(chip)[0] & bit(5)
    run(chip, (CTRL, 0, 0, 0x100))                            # release: line drops to 0
    assert pins(chip)[0] & bit(5) == 0


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS ", name)
            except Exception as ex:                          # noqa: BLE001
                failed += 1
                print("FAIL ", name, type(ex).__name__, ex)
    sys.exit(1 if failed else 0)
