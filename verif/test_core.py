"""Lockstep verification: pe_core RTL vs model/sim.py, compared every clock cycle.

Each cycle compares: pins (uo, uio_out, uio_oe), FLAGS, host read data, and per
engine PC, X, Y, OSR, ISR, shift counts, delay, CRC, FIFO levels.

Run:  cd verif && make
      make TESTCASE=test_random_lockstep SEEDS=50
"""
import collections
import json
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
from asm import assemble                                    # noqa: E402
from protocols import (uart_wave, i2c_word, i2c_wired_and, I2CTarget,  # noqa: E402
                       spi_word, SPITarget, JTAGTap, jtag_words, jtag_read_idcode_seq,
                       ws2812_decode)
from protocols import (shift_segments, shift_read_bits, swd_line_reset, swd_read,  # noqa: E402
                       swd_write, swd_parse_read, SWDTarget, mdio_read, mdio_write, MDIOPhy,
                       bidir_line, ps2_wave, crc8_maxim, onewire_word, OneWireDevice,
                       spi_controller_wave, nec_words, IRReceiver, nec_decode,
                       manchester_frame, manchester_find, manchester_decode_wave,
                       uart_wave_parity, uart_decode_parity)
from protocols import (crc8_smbus, i2c_pec_word, i2c_controller_gen, I2CTargetHost,  # noqa: E402
                       usb_crc16, usb_packet, usb_ls_decode, can_tx_words, can_decode,
                       can_stuff, can_frame_bits, CANNode)
from protocols import (hdlc_frame, hdlc_decode_wave, hdlc_rx_frames,  # noqa: E402
                       can_parse_destuffed, manchester_frame, manchester_find,
                       manchester_decode_wave)
import protocols as P  # noqa: E402
from sim import (Chip, CFG_FIELDS, N_CFG_REGS, WR_IMEM, WR_CFG, WR_TXF,  # noqa: E402
                 RD_RXF, RD_STATUS, CTRL, EXEC, STEP, RD_DBG, WR_GLB, RD_GLB,
                 G_TS, G_TS_DIV, G_FLAGS_SET, G_FLAGS_CLR, G_ERR, G_PIN_CONFLICT, G_IRQ,
                 G_IRQ_CFG, G_TX_LEVEL, G_RX_LEVEL, ERR_TXF_OVF, ERR_SPI_ABORT, ERR_RXF_UDF,
                 ERR_BAD_CMD, ERR_PUSH_DROP, ERR_PIN_DENIED)

N = int(os.environ.get("N", "4"))    # engines in pe_core (silicon: 3)
PROG_DIR = os.path.join(HERE, "..", "programs")
READS = (RD_RXF, RD_STATUS, RD_DBG, RD_GLB)

# dbg port layout (see pe_engine.v)
DBG_FIELDS = [("pc", 0, 5), ("x", 5, 16), ("y", 21, 16), ("osr", 37, 16), ("isr", 53, 16),
              ("osr_cnt", 69, 5), ("isr_cnt", 74, 5), ("delay", 79, 5), ("crc", 84, 16),
              ("crc_on", 100, 1), ("tx_cnt", 101, 3), ("rx_cnt", 104, 3), ("crc_val", 107, 16)]


def model_fields(e):
    return {"pc": e.pc, "x": e.x, "y": e.y, "osr": e.osr, "isr": e.isr,
            "osr_cnt": e.osr_cnt, "isr_cnt": e.isr_cnt, "delay": e.delay, "crc": e.crc,
            "crc_on": int(e.crc_on), "tx_cnt": len(e.txf), "rx_cnt": len(e.rxf),
            "crc_val": e.crc_value()}


def prog(name):
    with open(os.path.join(PROG_DIR, name)) as fh:
        return assemble(fh.read())


_TRACE = open(os.environ["COV_TRACE"], "a", buffering=1) if os.environ.get("COV_TRACE") else None


def trace(rst_n, pins_lo, uio, op, abort=False):
    """Optional stimulus trace (COV_TRACE=file) replayed by verif/coverage for RTL coverage."""
    if _TRACE:
        hv, cmd, eng, addr, data = (0, 0, 0, 0, 0) if op is None else (1,) + tuple(op)
        _TRACE.write("%d %d %d %d %d %d %d %d %d\n" % (rst_n, pins_lo, uio, hv, cmd, eng, addr,
                                                       data, int(abort)))


class Lockstep:
    def __init__(self, dut):
        self.dut = dut
        self.model = Chip(N)
        self.ncycles = 0
        self.clk_started = False
        self.idle = (0, 0)            # (pins_lo, uio) driven when a cycle gives none
        self.last = (0, 0, 0)         # outputs after the last cycle

    async def reset(self):
        d = self.dut
        if not self.clk_started:
            cocotb.start_soon(Clock(d.clk, 10, "ns").start())
            self.clk_started = True
        for sig in (d.h_valid, d.h_cmd, d.h_eng, d.h_addr, d.h_data, d.h_abort, d.pin_in_lo,
                    d.uio_in):
            sig.value = 0
        d.rst_n.value = 0
        for _ in range(3):
            trace(0, 0, 0, None)
            await RisingEdge(d.clk)
        await FallingEdge(d.clk)
        d.rst_n.value = 1
        self.model = Chip(N)

    async def cycle(self, op=None, pins_lo=None, uio=None, abort=False):
        """One clock: drive inputs (at falling edge), clock RTL and model, compare.
        abort=True pulses h_abort (SPI frame aborted) in this cycle."""
        d = self.dut
        pins_lo = self.idle[0] if pins_lo is None else pins_lo
        uio = self.idle[1] if uio is None else uio
        d.pin_in_lo.value = pins_lo
        d.uio_in.value = uio
        if op is None:
            d.h_valid.value = 0
        else:
            cmd, eng, addr, data = op
            d.h_valid.value, d.h_cmd.value, d.h_eng.value = 1, cmd, eng
            d.h_addr.value, d.h_data.value = addr, data
        d.h_abort.value = int(abort)
        trace(1, pins_lo, uio, op, abort)
        await Timer(1, "ns")
        rtl_rd = int(d.h_rdata.value) if op is not None and op[0] in READS else None

        await RisingEdge(d.clk)
        (m_uo, m_uio, m_oe), m_rd = self.model.cycle(pins_lo << 3, uio, op, spi_abort=abort)
        await ReadOnly()
        self.ncycles += 1
        c = self.ncycles
        errs = []
        if rtl_rd is not None and rtl_rd != m_rd:
            errs.append(f"host read {op}: rtl={rtl_rd:#06x} model={m_rd:#06x}")
        got = (int(d.uo_pins.value), int(d.uio_out.value), int(d.uio_oe.value))
        if got != (m_uo, m_uio, m_oe):
            errs.append(f"pins rtl(uo,uio,oe)={[hex(v) for v in got]} "
                        f"model={[hex(v) for v in (m_uo, m_uio, m_oe)]}")
        if int(d.flags.value) != self.model.flags_q:
            errs.append(f"flags rtl={int(d.flags.value):#04x} model={self.model.flags_q:#04x}")
        if int(d.err.value) != self.model.err:
            errs.append(f"ERR rtl={int(d.err.value):#06x} model={self.model.err:#06x}")
        if int(d.pin_conflict.value) != self.model.pin_conflict:
            errs.append(f"PIN_CONFLICT rtl={int(d.pin_conflict.value):#06x} "
                        f"model={self.model.pin_conflict:#06x}")
        for i in range(N):                       # raw pin state of every engine (not masked)
            u = d.g_eng[i].u_eng
            m = self.model
            for name, arr in (("out_val", m.out_val), ("out_own", m.out_own),
                              ("oe_val", m.oe_val), ("oe_own", m.oe_own)):
                mv = sum(int(b) << p for p, b in enumerate(arr[i]))
                rv = int(getattr(u, name).value)
                if rv != mv:
                    errs.append(f"eng{i}.{name}: rtl={rv:#07x} model={mv:#07x}")
        dbg = int(d.dbg_flat.value)
        for i, e in enumerate(self.model.eng):
            word = (dbg >> (128 * i)) & ((1 << 128) - 1)
            mf = model_fields(e)
            for name, lsb, w in DBG_FIELDS:
                rv = (word >> lsb) & ((1 << w) - 1)
                if rv != mf[name]:
                    errs.append(f"eng{i}.{name}: rtl={rv:#x} model={mf[name]:#x}")
        if errs:
            raise AssertionError(f"lockstep mismatch at cycle {c} (op={op}):\n  " + "\n  ".join(errs))
        await FallingEdge(d.clk)
        self.last = got
        return got, rtl_rd

    # ---------- host helpers (one transaction per cycle) ----------
    async def load(self, eng, p, **fields):
        for i, w in enumerate(p.words):
            await self.cycle((WR_IMEM, eng, i, w))
        fields = dict(wrap_bottom=p.wrap_bottom, wrap_top=p.wrap_top, side_count=p.side_count,
                      side_opt=p.side_opt, side_pindir=p.side_pindir, **fields)
        regs = list(self.model.eng[eng].regs)
        for name, v in fields.items():
            r, lsb, w = CFG_FIELDS[name]
            regs[r] = (regs[r] & ~(((1 << w) - 1) << lsb)) | ((v & ((1 << w) - 1)) << lsb)
        for r, v in enumerate(regs):
            if v != self.model.eng[eng].regs[r]:
                await self.cycle((WR_CFG, eng, r, v))

    async def ctrl(self, enable_mask, restart_mask=0):
        await self.cycle((CTRL, 0, 0, (restart_mask << 4) | enable_mask))


def uart_decode(samples, period):
    out, i, n = [], 0, len(samples)
    while i < n and samples[i] == 0:
        i += 1
    while True:
        while i < n and samples[i] == 1:
            i += 1
        if i >= n:
            break
        mid = i + period // 2
        if mid + period * 9 >= n:
            break
        assert samples[mid] == 0
        b = sum(samples[mid + period * (k + 1)] << k for k in range(8))
        assert samples[mid + period * 9] == 1, "framing error"
        out.append(b)
        i = mid + period * 9
    return out


# ============================== directed tests ==============================
@cocotb.test()
async def test_uart_tx(dut):
    ls = Lockstep(dut)
    await ls.reset()
    TX, DIV = 5, 4
    await ls.load(0, prog("uart_tx.asm"), clkdiv_int=DIV, out_base=TX, out_count=1,
                  side_base=TX, out_shr=1)
    await ls.ctrl(0b0001, 0b0001)
    data, pending, samples = [0x55, 0xA3, 0x00, 0xFF, 0x0F], [0x55, 0xA3, 0x00, 0xFF, 0x0F], []
    for _ in range(2500):
        op = None
        if pending and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, pending.pop(0))
        (uo, _, _), _ = await ls.cycle(op)
        samples.append(uo & 1)
    assert uart_decode(samples, DIV * 8) == data
    dut._log.info(f"UART TX ok, {ls.ncycles} cycles in lockstep")


@cocotb.test()
async def test_spi_mode0_loopback(dut):
    ls = Lockstep(dut)
    await ls.reset()
    await ls.load(0, prog("spi_mode0.asm"), clkdiv_int=4, side_base=6, out_base=7, out_count=1,
                  in_base=0, autopull=1, autopush=1, pull_thresh=8, push_thresh=8)
    await ls.ctrl(0b0001, 0b0001)
    data = [0xA5, 0x3C, 0xFF, 0x01, 0x80]
    pending, rx, uo = list(data), [], 0
    for _ in range(1500):
        op = None
        if pending and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, pending.pop(0) << 8)
        elif ls.model.eng[0].rxf:
            op = (RD_RXF, 0, 0, 0)
        (uo, _, _), rd = await ls.cycle(op, pins_lo=(uo >> 2) & 1)   # MOSI -> MISO loopback
        if op and op[0] == RD_RXF:
            rx.append(rd & 0xFF)
    assert rx == data, f"rx={rx}"


@cocotb.test()
async def test_crc8_smbus(dut):
    ls = Lockstep(dut)
    await ls.reset()
    await ls.load(0, prog("crc_stream.asm"), crc_poly=0x07, crc_init=0, crc_width=8)
    await ls.ctrl(0b0001, 0b0001)
    pending = list(b"123456789")
    for _ in range(200):
        op = None
        if pending and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, pending.pop(0) << 8)
        await ls.cycle(op)
    _, crc = await ls.cycle((RD_DBG, 0, 5, 0))
    assert crc == 0xF4, f"crc={crc:#x}"


@cocotb.test()
async def test_flags_and_debug(dut):
    ls = Lockstep(dut)
    await ls.reset()
    await ls.load(1, assemble("wait 1 flag 3\nset x, 21\nidle: jmp idle"))
    await ls.load(0, assemble("flag set 3\nidle: jmp idle"))
    await ls.ctrl(0b0010, 0b0011)                  # only engine 1 runs: waits on flag
    for _ in range(10):
        await ls.cycle()
    # engine 0 is disabled: single-step it from the host to raise the flag
    await ls.cycle((STEP, 0, 0, 0))
    for _ in range(5):
        await ls.cycle()
    _, x1 = await ls.cycle((RD_DBG, 1, 1, 0))
    assert x1 == 21
    # force-execute an instruction on disabled engine 0
    await ls.cycle((EXEC, 0, 0, assemble("set y, 9").words[0]))
    _, y0 = await ls.cycle((RD_DBG, 0, 2, 0))
    assert y0 == 9


# ============================== week 3: UART RX, I2C ==============================
@cocotb.test()
async def test_uart_rx(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (1, 0)                                # RX line idle high during setup
    DIV = 4
    await ls.load(0, prog("uart_rx.asm"), clkdiv_int=DIV, in_base=0, jmp_pin=0, in_shr=1)
    await ls.ctrl(0b0001, 0b0001)
    data, rx = [0x55, 0xA3, 0x00, 0xFF, 0x81, 0x3C], []
    wave = uart_wave(data[:3], DIV * 8) + uart_wave([0x99], DIV * 8, bad_stop={0}) \
        + uart_wave(data[3:], DIV * 8)
    for lvl in wave:
        op = (RD_RXF, 0, 0, 0) if ls.model.eng[0].rxf else None
        _, rd = await ls.cycle(op, pins_lo=lvl)
        if op:
            rx.append(rd & 0xFF)
    assert rx == data, f"rx={[hex(v) for v in rx]}"
    _, status = await ls.cycle((RD_STATUS, 0, 0, 0))
    assert status & 0x100, "framing error should raise IRQ"


@cocotb.test()
async def test_i2c_controller(dut):
    ls = Lockstep(dut)
    for stretch in (0, 25):
        await ls.reset()
        ls.idle = (0, 0b11)                         # SDA/SCL pulled up
        await ls.load(0, prog("i2c_controller.asm"), clkdiv_int=2, set_base=12, set_count=2,
                      out_base=12, out_count=1, in_base=12, side_base=13)
        await ls.ctrl(0b0001, 0b0001)
        tgt = I2CTarget(addr=0x50, stretch=stretch)
        A = 0x50 << 1
        words = [i2c_word(A, start=True), i2c_word(0x10), i2c_word(0xAB), i2c_word(0xCD, stop=True),
                 i2c_word(A, start=True), i2c_word(0x10), i2c_word(A | 1, start=True),
                 i2c_word(0xFF, ack_bit=0), i2c_word(0xFF, ack_bit=1, stop=True)]
        pending, rx, uio_out, uio_oe, settle = list(words), [], 0, 0, None
        for _ in range(30000):
            sda, scl, uio_in = i2c_wired_and(uio_out, uio_oe, tgt)
            tgt.step(sda, scl)
            op = None
            if pending and len(ls.model.eng[0].txf) < 4:
                op = (WR_TXF, 0, 0, pending.pop(0))
            elif ls.model.eng[0].rxf:
                op = (RD_RXF, 0, 0, 0)
            (_, uio_out, uio_oe), rd = await ls.cycle(op, 0, uio_in)
            if op and op[0] == RD_RXF:
                rx.append(rd & 0x1FF)
            if settle is None and len(rx) == len(words):
                settle = 300
            if settle is not None:
                settle -= 1
                if settle == 0:
                    break
        acks = [w & 1 for w in rx]
        assert acks[:7] == [0] * 7, f"stretch={stretch} acks={acks}"
        assert [(w >> 1) & 0xFF for w in rx[7:]] == [0xAB, 0xCD], [hex(w) for w in rx]
        assert tgt.mem[0x10:0x12] == bytes([0xAB, 0xCD])
        assert tgt.log.count(("stop", None)) == 2
        dut._log.info(f"I2C stretch={stretch}: write+read ok, {ls.ncycles} cycles lockstep")


# ============================== SPI modes + CS, JTAG, WS2812 ==============================
async def run_device(ls, device_step, words, ncycles, eng=0, rx_mask=0xFFFF):
    """Lockstep loop with a reference device: device_step(uo, uio_out, uio_oe) returns
    (pins_lo, uio_in) for the next cycle. Streams words to TX, collects RX."""
    pending, rx, uo, uio_out, uio_oe, samples = list(words), [], 0, 0, 0, []
    for _ in range(ncycles):
        pins_lo, uio_in = device_step(uo, uio_out, uio_oe)
        op = None
        if pending and len(ls.model.eng[eng].txf) < 4:
            op = (WR_TXF, eng, 0, pending.pop(0))
        elif ls.model.eng[eng].rxf:
            op = (RD_RXF, eng, 0, 0)
        (uo, uio_out, uio_oe), rd = await ls.cycle(op, pins_lo, uio_in)
        samples.append(uo)
        if op and op[0] == RD_RXF:
            rx.append(rd & rx_mask)
    return rx, samples


@cocotb.test()
async def test_spi_modes_with_cs(dut):
    ls = Lockstep(dut)
    for mode in range(4):
        await ls.reset()
        await ls.load(0, prog(f"spi_mode{mode}_cs.asm"), clkdiv_int=4, side_base=6, out_base=7,
                      out_count=1, in_base=0, set_base=8, set_count=1)
        await ls.ctrl(0b0001, 0b0001)
        tgt = SPITarget(mode, [0xAA, 0xC2, 0x28, 0x55, 0x66])

        def dev(uo, _uio_out, _uio_oe, tgt=tgt):
            tgt.step((uo >> 3) & 1, (uo >> 1) & 1, (uo >> 2) & 1)
            return tgt.miso, 0

        words = [spi_word(0x9F), spi_word(0x00), spi_word(0x00, last=True),
                 spi_word(0x03), spi_word(0x10, last=True)]
        rx, samples = await run_device(ls, dev, words, 2500, rx_mask=0xFF)
        assert [t for t in tgt.transactions if t] == [[0x9F, 0, 0], [0x03, 0x10]], f"mode {mode}"
        assert rx == [0xAA, 0xC2, 0x28, 0x55, 0x66], f"mode {mode}: {[hex(v) for v in rx]}"
        assert (samples[-1] >> 1) & 1 == mode >> 1 and (samples[-1] >> 3) & 1 == 1
        dut._log.info(f"SPI mode {mode} + CS ok")


@cocotb.test()
async def test_jtag_idcode(dut):
    ls = Lockstep(dut)
    await ls.reset()
    await ls.load(0, prog("jtag.asm"), clkdiv_int=2, side_base=6, out_base=7, out_count=2,
                  in_base=0, out_shr=1, in_shr=1, autopull=1, autopush=1,
                  pull_thresh=16, push_thresh=16)
    await ls.ctrl(0b0001, 0b0001)
    tap = JTAGTap(idcode=0x1BA01477)

    def dev(uo, _o, _e):
        tap.step((uo >> 1) & 1, (uo >> 3) & 1, (uo >> 2) & 1)
        return tap.tdo, 0

    seq, first = jtag_read_idcode_seq()
    words, nclk = jtag_words(seq)
    rx, _ = await run_device(ls, dev, words, nclk * 10 + 200)
    tdo = [(w >> k) & 1 for w in rx for k in range(16)]
    idcode = sum(b << k for k, b in enumerate(tdo[first:first + 32]))
    assert idcode == 0x1BA01477, f"IDCODE {idcode:#010x}"
    assert tap.state == "RTI"


@cocotb.test()
async def test_ws2812(dut):
    ls = Lockstep(dut)
    await ls.reset()
    await ls.load(0, prog("ws2812.asm"), clkdiv_int=7, clkdiv_frac=128, side_base=6,
                  autopull=1, pull_thresh=8)
    await ls.ctrl(0b0001, 0b0001)
    grb = [0xFF, 0x00, 0x80, 0x01, 0x7E, 0xA5]
    _, samples = await run_device(ls, lambda *a: (0, 0), [b << 8 for b in grb],
                                  len(grb) * 8 * 75 + 400)
    assert ws2812_decode([(u >> 1) & 1 for u in samples], 7.5) == grb


# ============================== concurrency: UART TX + I2C ==============================
@cocotb.test()
async def test_concurrent_uart_and_i2c(dut):
    """Engine 0 = UART TX (uo[0]), engine 1 = I2C controller (uio[0]=SDA, uio[1]=SCL),
    running at the same time with interleaved host traffic."""
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (0, 0b11)
    DIV = 4
    await ls.load(0, prog("uart_tx.asm"), clkdiv_int=DIV, out_base=5, out_count=1,
                  side_base=5, out_shr=1)
    await ls.load(1, prog("i2c_controller.asm"), clkdiv_int=2, set_base=12, set_count=2,
                  out_base=12, out_count=1, in_base=12, side_base=13)
    await ls.ctrl(0b0011, 0b0011)
    tgt = I2CTarget(addr=0x50, stretch=10)
    A = 0x50 << 1
    uart_tx = list(b"Hello, I2C!")
    i2c_tx = [i2c_word(A, start=True), i2c_word(0x20), i2c_word(0x11), i2c_word(0x22),
              i2c_word(0x33, stop=True),
              i2c_word(A, start=True), i2c_word(0x20), i2c_word(A | 1, start=True),
              i2c_word(0xFF, ack_bit=0), i2c_word(0xFF, ack_bit=0),
              i2c_word(0xFF, ack_bit=1, stop=True)]
    up, ip, i2c_rx, samples = list(uart_tx), list(i2c_tx), [], []
    uio_out = uio_oe = 0
    overlap = 0
    for cyc in range(12000):
        sda, scl, uio_in = i2c_wired_and(uio_out, uio_oe, tgt)
        tgt.step(sda, scl)
        op = None
        if cyc % 2 == 0 and up and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, up.pop(0))
        elif ip and len(ls.model.eng[1].txf) < 4:
            op = (WR_TXF, 1, 0, ip.pop(0))
        elif ls.model.eng[1].rxf:
            op = (RD_RXF, 1, 0, 0)
        (uo, uio_out, uio_oe), rd = await ls.cycle(op, 0, uio_in)
        samples.append(uo & 1)
        if op and op[0] == RD_RXF:
            i2c_rx.append(rd & 0x1FF)
        # both engines busy on their buses in the same cycle
        if (uo & 1) == 0 and (uio_oe & 3):
            overlap += 1
    assert uart_decode(samples, DIV * 8) == uart_tx
    assert [w & 1 for w in i2c_rx[:8]] == [0] * 8, f"acks {[w & 1 for w in i2c_rx]}"
    assert [(w >> 1) & 0xFF for w in i2c_rx[8:]] == [0x11, 0x22, 0x33]
    assert tgt.mem[0x20:0x23] == bytes([0x11, 0x22, 0x33])
    assert overlap > 1000, f"engines barely overlapped ({overlap} cycles)"
    dut._log.info(f"UART + I2C concurrently: {overlap} cycles with both buses active")


# ============================== batch A: SWD, MDIO, PS/2, 1-Wire, SPI target, IR, ...
async def run_multi(ls, device_step, tx, ncycles, rx_engines=(0,)):
    """Lockstep loop: device_step(uo, uio_out, uio_oe) -> (pins_lo, uio_in). tx: [(eng, word)].
    One host transaction per cycle: TX pushes first, otherwise RX reads."""
    pending, rx, outs, samples = list(tx), {e: [] for e in rx_engines}, (0, 0, 0), []
    for _ in range(ncycles):
        pins_lo, uio_in = device_step(*outs)
        op = None
        if pending and len(ls.model.eng[pending[0][0]].txf) < 4:
            e, w = pending.pop(0)
            op = (WR_TXF, e, 0, w)
        else:
            for e in rx_engines:
                if ls.model.eng[e].rxf:
                    op = (RD_RXF, e, 0, 0)
                    break
        outs, rd = await ls.cycle(op, pins_lo, uio_in)
        samples.append(outs[0])
        if op and op[0] == RD_RXF:
            rx[op[1]].append(rd)
    return rx, samples


SHIFT_CFG = dict(clkdiv_int=2, side_base=6, out_base=13, out_count=1, in_base=13, set_base=13,
                 set_count=1, out_shr=1, in_shr=1, autopull=1, pull_thresh=16)


async def shift_run(ls, dev, segs, cycles):
    words, reads = shift_segments(segs)

    def step(uo, uio_out, uio_oe):
        line = bidir_line(uio_out, uio_oe, 1, dev.drive)
        dev.step((uo >> 1) & 1, line)
        return 0, (line << 1) | 1
    rx, _ = await run_multi(ls, step, [(0, w) for w in words], cycles)
    return shift_read_bits(rx[0], reads)


@cocotb.test()
async def test_swd(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (0, 0b10)
    await ls.load(0, prog("bidir_shift.asm"), **SHIFT_CFG)
    await ls.ctrl(0b0001, 0b0001)
    tgt = SWDTarget(dpidr=0x2BA01477)
    segs = (swd_line_reset() + swd_read(0, 0) + [("w", [0, 0])] + swd_write(0, 1, 0x50000000)
            + swd_read(0, 1))
    bits = await shift_run(ls, tgt, segs, 6000)
    assert swd_parse_read(bits[0:38]) == (1, 0x2BA01477, True)
    assert bits[39:42] == [1, 0, 0]
    assert swd_parse_read(bits[43:81]) == (1, 0xF0000000, True)


@cocotb.test()
async def test_mdio(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (0, 0b10)
    await ls.load(0, prog("bidir_shift.asm"), **SHIFT_CFG)
    await ls.ctrl(0b0001, 0b0001)
    phy = MDIOPhy(phyad=1, regs={2: 0x0022, 3: 0x1622})
    bits = await shift_run(ls, phy, mdio_read(1, 2) + mdio_write(1, 0, 0x1140) + mdio_read(1, 0),
                           5000)
    vals = [sum(x << (15 - k) for k, x in enumerate(bits[18 * i + 2:18 * i + 18])) for i in range(2)]
    assert vals == [0x0022, 0x1140], [hex(v) for v in vals]


@cocotb.test()
async def test_ps2_rx(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (0b11, 0)
    await ls.load(0, prog("ps2_rx.asm"), in_base=0, in_shr=1, crc_width=1, crc_poly=1,
                  crc_snoop_in=1)
    await ls.ctrl(0b0001, 0b0001)
    keys = [0x1C, 0xF0, 0x1C, 0x5A]
    wave = iter(ps2_wave(keys, half=24, bad_parity={2}))

    def step(*_):
        clk, data = next(wave, (1, 1))
        return data | (clk << 1), 0
    rx, _ = await run_multi(ls, step, [], 24 * 2 * 11 * 4 + 24 * 4 * 5 + 50)
    assert [(w >> 1) & 0xFF for w in rx[0]] == keys
    _, status = await ls.cycle((RD_STATUS, 0, 0, 0))
    assert status & 0x100


@cocotb.test()
async def test_onewire_read_rom(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (0, 1)
    await ls.load(0, prog("onewire.asm"), clkdiv_int=6, set_base=12, set_count=1, out_base=12,
                  out_count=1, in_base=12, out_shr=1, in_shr=1, crc_poly=0x31, crc_width=8,
                  crc_snoop_in=1)
    await ls.ctrl(0b0001, 0b0001)
    rom7 = [0x28, 0xA2, 0xD9, 0x84, 0x00, 0x16, 0x02]
    dev = OneWireDevice(rom7, clocks_per_us=3)

    def step(uo, uio_out, uio_oe):
        master_low = bool(uio_oe & 1) and not (uio_out & 1)
        dev.step(master_low)
        return 0, 0 if (master_low or dev.pull) else 1
    tx = [(0, onewire_word(0)), (0, onewire_word(1, 0x33))] + [(0, onewire_word(2))] * 8
    rx, _ = await run_multi(ls, step, tx, 24000)
    assert rx[0][0] & 1 == 0
    assert [w >> 8 for w in rx[0][1:]] == rom7 + [crc8_maxim(rom7)]
    _, crc = await ls.cycle((RD_DBG, 0, 5, 0))
    assert crc == 0


@cocotb.test()
async def test_spi_target(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (0b100, 0)
    await ls.load(0, prog("spi_target.asm"), in_base=0, jmp_pin=2, out_base=5, out_count=1)
    await ls.ctrl(0b0001, 0b0001)
    wave, rises = spi_controller_wave([[0x9F, 0x00, 0x00], [0x03, 0x10]], half=8)
    rises, miso, it = set(rises), [], iter(enumerate(wave))

    def step(uo, *_):
        i, (mosi, sck, cs) = next(it, (None, (0, 0, 1)))
        if i in rises:
            miso.append(uo & 1)
        return mosi | (sck << 1) | (cs << 2), 0
    replies = [0xAA, 0xC2, 0x28, 0x55, 0x66]
    rx, _ = await run_multi(ls, step, [(0, r << 8) for r in replies], len(wave) + 50)
    assert [w & 0xFF for w in rx[0]] == [0x9F, 0x00, 0x00, 0x03, 0x10]
    assert [sum(miso[8 * j + k] << (7 - k) for k in range(8)) for j in range(5)] == replies


@cocotb.test()
async def test_nec_ir_loopback(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (1, 0)
    await ls.load(0, prog("ir_tx.asm"), clkdiv_int=2, set_base=5, set_count=1, out_shr=1)
    await ls.load(1, prog("pulse_capture.asm"), clkdiv_int=4, in_base=0, jmp_pin=0)
    await ls.ctrl(0b0011, 0b0011)
    irr = IRReceiver(window=40)
    rx, _ = await run_multi(ls, lambda uo, *_: (irr.step(uo & 1), 0),
                            [(0, w) for w in nec_words(0x04, 0x08)], 48000, rx_engines=(1,))
    assert nec_decode(rx[1]) == (0x04, 0x08)


@cocotb.test()
async def test_manchester_loopback(dut):
    ls = Lockstep(dut)
    await ls.reset()
    await ls.load(0, prog("manchester_tx.asm"), side_base=5, autopull=1, pull_thresh=8,
                  out_shr=1)
    await ls.load(1, prog("manchester_rx.asm"), in_base=0, jmp_pin=0, in_shr=1, autopush=1,
                  push_thresh=16)
    await ls.ctrl(0b0011, 0b0011)
    payload = list(b"Manchester!")
    rx, samples = await run_multi(ls, lambda uo, *_: (uo & 1, 0),
                                  [(0, b) for b in manchester_frame(payload)], 3500,
                                  rx_engines=(1,))
    rx_bits = [(w >> k) & 1 for w in rx[1] for k in range(16)]
    assert manchester_find(rx_bits, nbytes=len(payload)) == payload
    tx_bits = manchester_decode_wave([u & 1 for u in samples], half=8)
    assert manchester_find(tx_bits, nbytes=len(payload)) == payload


@cocotb.test()
async def test_uart_parity_and_rs485(dut):
    ls = Lockstep(dut)
    for odd in (0, 1):
        await ls.reset()
        ls.idle = (1, 0)
        P = dict(crc_width=1, crc_poly=1, crc_init=odd)
        await ls.load(0, prog("uart_tx_parity.asm"), clkdiv_int=4, out_base=5, out_count=1,
                      side_base=5, out_shr=1, **P)
        await ls.load(1, prog("uart_rx_parity.asm"), clkdiv_int=4, in_base=0, jmp_pin=0,
                      in_shr=1, crc_snoop_in=1, **P)
        await ls.ctrl(0b0011, 0b0011)
        wave = iter(uart_wave_parity([0x3C, 0x81, 0x55], 32, odd=bool(odd), bad_parity={1}))
        rx, samples = await run_multi(ls, lambda *_: (next(wave, 1), 0),
                                      [(0, b) for b in (0x00, 0x7F, 0xA5)], 2500,
                                      rx_engines=(1,))
        frames = uart_decode_parity([u & 1 for u in samples], 32)
        assert [b for b, _ in frames] == [0x00, 0x7F, 0xA5]
        assert all(p == (bin(b).count("1") + odd) & 1 for b, p in frames)
        assert [w & 0xFF for w in rx[1]] == [0x3C, 0x81, 0x55]
        _, status = await ls.cycle((RD_STATUS, 0, 0, 0))
        assert status & 0x200
    # RS-485 direction control
    await ls.reset()
    await ls.load(0, prog("uart_tx_rs485.asm"), clkdiv_int=4, out_base=5, out_count=1,
                  side_base=5, out_shr=1, set_base=6, set_count=1)
    await ls.ctrl(0b0001, 0b0001)
    _, samples = await run_multi(ls, lambda *_: (0, 0), [(0, b) for b in (0x11, 0x22)], 1400)
    tx, de = [u & 1 for u in samples], [(u >> 1) & 1 for u in samples]
    assert uart_decode(tx, 32) == [0x11, 0x22]
    first = tx.index(1)
    assert all(de[i] for i in range(first, len(tx)) if tx[i] == 0) and de[-1] == 0


# ============================== constrained random ==============================
# ============================== Batch B: SMBus PEC, I2C target, USB LS, CAN ==============================
I2C_CFG = dict(clkdiv_int=2, set_base=12, set_count=2, out_base=12, out_count=1, in_base=12,
               side_base=13)


async def ls_i2c_ctrl(ls, tgt, words, max_cycles=20000):
    pending, rx, settle = list(words), [], None
    _, uio_out, uio_oe = ls.last
    for _ in range(max_cycles):
        sda, scl, uio_in = i2c_wired_and(uio_out, uio_oe, tgt)
        tgt.step(sda, scl)
        op = None
        if pending and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, pending.pop(0))
        elif ls.model.eng[0].rxf:
            op = (RD_RXF, 0, 0, 0)
        (_, uio_out, uio_oe), rd = await ls.cycle(op, 0, uio_in)
        if op and op[0] == RD_RXF:
            rx.append(rd & 0x1FF)
        if settle is None and not pending and len(rx) == len(words):
            settle = 300
        if settle is not None:
            settle -= 1
            if settle == 0:
                break
    return rx


@cocotb.test()
async def test_smbus_pec(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (0, 0b11)
    await ls.load(0, prog("i2c_controller_pec.asm"), crc_poly=0x07, crc_width=8, crc_snoop_in=1,
                  **I2C_CFG)
    await ls.ctrl(0b0001, 0b0001)
    tgt = I2CTarget(addr=0x50, pec=True)
    A = 0x50 << 1
    rx = await ls_i2c_ctrl(ls, tgt, [i2c_pec_word(A, start=True, pec_reset=True),
                                     i2c_pec_word(0x10), i2c_pec_word(0xAB)])
    _, pec = await ls.cycle((RD_DBG, 0, 5, 0), 0, i2c_wired_and(*ls.last[1:], tgt)[2])
    assert pec == crc8_smbus([A, 0x10, 0xAB]), hex(pec)
    rx += await ls_i2c_ctrl(ls, tgt, [i2c_pec_word(pec, stop=True)])
    assert [w & 1 for w in rx] == [0] * 4 and tgt.mem[0x10] == 0xAB
    rx = await ls_i2c_ctrl(ls, tgt, [i2c_pec_word(A, start=True, pec_reset=True),
                                     i2c_pec_word(0x10), i2c_pec_word(A | 1, start=True),
                                     i2c_pec_word(0xFF, ack_bit=0),
                                     i2c_pec_word(0xFF, ack_bit=1, stop=True)])
    assert (rx[3] >> 1) & 0xFF == 0xAB
    _, chk = await ls.cycle((RD_DBG, 0, 5, 0), 0, i2c_wired_and(*ls.last[1:], tgt)[2])
    assert chk == 0, hex(chk)
    dut._log.info(f"SMBus PEC write/read ok (PEC {pec:#04x}), {ls.ncycles} cycles lockstep")


@cocotb.test()
async def test_i2c_target(dut):
    ls = Lockstep(dut)
    await ls.reset()
    ls.idle = (0, 0b11)
    await ls.load(0, prog("i2c_target.asm"), in_base=12, out_base=12, out_count=1, jmp_pin=13,
                  side_base=13, out_shr=1)
    await ls.ctrl(0b0001, 0b0001)
    host = I2CTargetHost(addr=0x42)
    A = 0x42 << 1
    ops = [("start",), ("write", A), ("write", 0x05), ("write", 0x11), ("write", 0x22), ("stop",),
           ("start",), ("write", A), ("write", 0x05), ("start",), ("write", A | 1),
           ("read", 0), ("read", 1), ("stop",),
           ("start",), ("write", 0x20 << 1), ("stop",)]
    results = []
    gen = i2c_controller_gen(ops, 20, results)
    pulls, uio_out, uio_oe, replies = next(gen), 0, 0, []
    for _ in range(30000):
        t_sda = bool(uio_oe & 1) and not (uio_out & 1)
        t_scl = bool(uio_oe & 2) and not (uio_out & 2)
        sda = 0 if (pulls[0] or t_sda) else 1
        scl = 0 if (pulls[1] or t_scl) else 1
        pulls = gen.send((sda, scl))
        op = None
        if replies and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, replies.pop(0))
        elif ls.model.eng[0].rxf:
            op = (RD_RXF, 0, 0, 0)
        (_, uio_out, uio_oe), rd = await ls.cycle(op, 0, sda | (scl << 1))
        if op and op[0] == RD_RXF:
            r = host.on_rx(rd)
            if r is not None:
                replies.append(r)
    assert results == [0, 0, 0, 0, 0, 0, 0, 0x11, 0x22, 1], results
    assert host.mem[5:7] == bytes([0x11, 0x22]) and host.events.count("Sr") == 1
    dut._log.info(f"I2C target: write, read with repeated START, NACKed address ok, "
                  f"{ls.ncycles} cycles lockstep")


@cocotb.test()
async def test_usb_ls_tx(dut):
    ls = Lockstep(dut)
    await ls.reset()
    await ls.load(0, prog("usb_ls_tx.asm"), clkdiv_int=2, clkdiv_frac=128, out_base=5,
                  out_count=2, set_base=5, set_count=2, in_base=5, out_shr=1, autopull=1,
                  pull_thresh=8)
    await ls.ctrl(0b0001, 0b0001)
    data = [0x01, 0xFF, 0xFF, 0x00, 0x7E, 0x3F]
    pkts = [usb_packet(0x3, data), usb_packet(0x2)]
    pending, levels = list(pkts[0]), []
    for cyc in range(4000):
        if cyc == 2600:
            pending = list(pkts[1])
        op = None
        if pending and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, pending.pop(0))
        (uo, _, _), _ = await ls.cycle(op)
        levels.append((uo & 1, (uo >> 1) & 1))
    got = usb_ls_decode(levels[10:], cpb=20)
    assert [p for p, _ in got] == [pkts[0][1:], pkts[1][1:]], got
    assert all(1.5 <= eop <= 2.5 for _, eop in got), got
    dut._log.info(f"USB LS: DATA0 (stuffed) + ACK packets decoded, {ls.ncycles} cycles lockstep")


async def can_lockstep(ls, node, words, cycles):
    from collections import deque
    pending, rx, delay, outs = list(words), {0: [], 1: []}, deque([1] * 3), (0, 0, 0)
    for _ in range(cycles):
        bus = (outs[0] & 1) & node.drive
        node.step(bus)
        delay.append(bus)
        rxd = delay.popleft()
        op = None
        if pending and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, pending.pop(0))
        else:
            for e in (0, 1):
                if ls.model.eng[e].rxf:
                    op = (RD_RXF, e, 0, 0)
                    break
        outs, rd = await ls.cycle(op, rxd, 0)
        if op and op[0] == RD_RXF:
            rx[op[1]].append(rd)
    raw = [(w >> k) & 1 for w in rx[1] for k in range(16)]
    return rx[0], can_decode(raw)


@cocotb.test()
async def test_can(dut):
    ls = Lockstep(dut)
    cases = [("ack", dict(ack=True), 0x123, [0xDE, 0xAD, 0xBE, 0xEF]),
             ("noack", dict(ack=False), 0x7FF, []),
             ("arb", dict(ack=True, send=(0x100, [0x55])), 0x123, [0x01])]
    for name, kw, ident, data in cases:
        await ls.reset()
        await ls.load(0, prog("can_tx.asm"), clkdiv_int=6, out_base=5, out_count=1, set_base=5,
                      set_count=1, jmp_pin=0, out_shr=1, autopull=1, pull_thresh=16)
        await ls.load(1, prog("can_rx.asm"), clkdiv_int=6, in_base=0, jmp_pin=0, in_shr=1,
                      autopush=1, push_thresh=16)
        await ls.ctrl(0b0011, 0b0011)
        node = CANNode(60, bus_at_start=0, **kw)
        words, ours = can_tx_words(ident, data)
        res, frames = await can_lockstep(ls, node, words, 9000)
        if name == "ack":
            assert res == [0xFFFF] and node.received == [(ident, data, True)], (res, node.received)
            assert frames == [(ident, data, True, 0)], frames
        elif name == "noack":
            assert res == [0xFFFE], res
        else:
            theirs = can_stuff(can_frame_bits(0x100, [0x55])) + [1]
            first = next(i for i in range(len(ours)) if ours[i] == 1 and theirs[i] == 0)
            assert res == [len(ours) - 1 - first], res
            assert frames[0][:3] == (0x100, [0x55], True), frames
        dut._log.info(f"CAN {name}: ok ({res}), {ls.ncycles} cycles lockstep")


# ============================== line coder (LINECODE) ==============================
async def ls_loop(ls, feeds, cycles, rx_engines=(1,)):
    """uo[0] looped back to ui[3] (engine pin 0). feeds: {eng: [(cycle, word)]}."""
    pend = {e: list(ws) for e, ws in feeds.items()}
    rx = {e: [] for e in rx_engines}
    levels = []
    for cyc in range(cycles):
        uo = ls.last[0]
        levels.append(uo)
        op = None
        for e, ws in pend.items():
            if ws and ws[0][0] <= cyc and len(ls.model.eng[e].txf) < 4:
                op = (WR_TXF, e, 0, ws.pop(0)[1])
                break
        if op is None:
            for e in rx_engines:
                if ls.model.eng[e].rxf:
                    op = (RD_RXF, e, 0, 0)
                    break
        _, rd = await ls.cycle(op, uo & 1, 0)
        if op and op[0] == RD_RXF:
            rx[op[1]].append(rd)
    return levels, rx


@cocotb.test()
async def test_linecode_usb_hdlc_manchester(dut):
    ls = Lockstep(dut)
    # USB low speed: hardware NRZI + bit stuffing (TX) and NRZI decode + destuffing (RX)
    await ls.reset()
    await ls.load(0, prog("usb_ls_tx_lc.asm"), clkdiv_int=2, clkdiv_frac=128, out_base=5,
                  set_base=5, set_count=2, out_shr=1, autopull=1, pull_thresh=8, linecode=2,
                  stuff_n=6, lc_diff=1)
    await ls.load(1, prog("usb_ls_rx.asm"), clkdiv_int=2, clkdiv_frac=128, in_base=0,
                  in_shr=1, autopush=1, push_thresh=8, linecode=2, stuff_n=6)
    await ls.ctrl(0b0011, 0b0011)
    pkt = usb_packet(0x3, [0x01, 0xFF, 0xFF, 0x7E, 0x3F])
    levels, rx = await ls_loop(ls, {0: [(0, b) for b in pkt]}, 2600)
    got = usb_ls_decode([(v & 1, (v >> 1) & 1) for v in levels[10:]], cpb=20)
    assert [p for p, _ in got] == [pkt[1:]], got
    assert rx[1][0] == 0xFFFF and [w >> 8 for w in rx[1][1:-1]] == pkt and rx[1][-1] == 0xFFFF
    dut._log.info("line coder: USB LS TX (NRZI + stuffing) and RX (decode + destuff) ok")

    # HDLC: zero insertion / deletion, flags, two frames
    await ls.reset()
    await ls.load(0, prog("hdlc_tx.asm"), clkdiv_int=2, out_base=5, set_base=5, set_count=1,
                  out_shr=1, autopull=1, pull_thresh=8, linecode=1, stuff_n=5)
    await ls.load(1, prog("hdlc_rx.asm"), clkdiv_int=2, in_base=0, in_shr=1, autopush=1,
                  push_thresh=8, linecode=1, stuff_n=5)
    await ls.ctrl(0b0011, 0b0011)
    f1, f2 = hdlc_frame([0xFF, 0x03, 0x7E, 0xFF, 0x7D]), hdlc_frame([0x01, 0xF8])
    levels, rx = await ls_loop(ls, {0: [(0, b) for b in f1] + [(1500, b) for b in f2]}, 3000)
    assert hdlc_decode_wave([v & 1 for v in levels], 16) == [f1, f2]
    assert hdlc_rx_frames(rx[1]) == [f1, f2], rx[1]
    dut._log.info("line coder: HDLC TX/RX (zero insertion, flags) ok")

    # Manchester at f_clk / 4 (2 clocks per half bit)
    await ls.reset()
    await ls.load(0, prog("manchester_tx_lc.asm"), out_base=5, out_shr=1, autopull=1,
                  pull_thresh=8, linecode=3)
    await ls.ctrl(0b0001, 0b0001)
    payload = [0xA7, 0x00, 0xFF, 0x3C]
    levels, _ = await ls_loop(ls, {0: [(0, b) for b in manchester_frame(payload)]}, 600,
                              rx_engines=())
    bits = manchester_decode_wave([v & 1 for v in levels], 2)
    assert manchester_find(bits, nbytes=len(payload)) == payload
    dut._log.info(f"line coder: Manchester TX ok, {ls.ncycles} cycles lockstep")


@cocotb.test()
async def test_linecode_can_destuff(dut):
    from collections import deque
    ls = Lockstep(dut)
    await ls.reset()
    await ls.load(0, prog("can_tx.asm"), clkdiv_int=6, out_base=5, out_count=1, set_base=5,
                  set_count=1, jmp_pin=0, out_shr=1, autopull=1, pull_thresh=16)
    await ls.load(1, prog("can_rx_lc.asm"), clkdiv_int=6, in_base=0, in_shr=1, autopush=1,
                  push_thresh=8, linecode=1, stuff_n=5, stuff_any=1)
    await ls.ctrl(0b0011, 0b0011)
    node = CANNode(60, ack=True, bus_at_start=0)
    words, _ = can_tx_words(0x0F0, [0x00, 0x00, 0xFF, 0xFF, 0x55])
    pending, rx, delay, outs = list(words), [], deque([1] * 3), (0, 0, 0)
    for _ in range(9000):
        bus = (outs[0] & 1) & node.drive
        node.step(bus)
        delay.append(bus)
        rxd = delay.popleft()
        op = None
        if pending and len(ls.model.eng[0].txf) < 4:
            op = (WR_TXF, 0, 0, pending.pop(0))
        elif ls.model.eng[1].rxf:
            op = (RD_RXF, 1, 0, 0)
        elif ls.model.eng[0].rxf:
            op = (RD_RXF, 0, 0, 0)
        outs, rd = await ls.cycle(op, rxd, 0)
        if op and op[0] == RD_RXF and op[1] == 1:
            rx.append(rd)
    body = rx[1:rx.index(0xFFFF, 1)]
    bits = [(w >> (8 + k)) & 1 for w in body for k in range(8)]
    assert can_parse_destuffed(bits) == (0x0F0, [0x00, 0x00, 0xFF, 0xFF, 0x55], True)
    dut._log.info(f"line coder: CAN RX destuffing ok, {ls.ncycles} cycles lockstep")


@cocotb.test()
async def test_fifo_edge_cases(dut):
    """PUSH / PULL at the FIFO limits: block stalls, noblock drops (RX) or copies X (TX),
    iffull / ifempty, autopush stall; RTL and model compared every cycle."""
    ls = Lockstep(dut)
    progs = [
        "set x, 7\nloop:\nmov isr, x\npush block\njmp x--, loop",          # fills RX, stalls
        "set x, 3\nloop:\nmov isr, x\npush noblock\njmp x--, loop\njmp loop",  # drops when full
        "set x, 21\nloop:\npull noblock\nmov y, osr\nmov isr, y\npush noblock\njmp loop",
        "set x, 9\nloop:\npull ifempty block\nout y, 4\nin y, 4\npush iffull block\njmp loop",
        "loop:\nin x, 4\njmp loop",                                         # autopush stall
    ]
    for i, src in enumerate(progs):
        await ls.reset()
        await ls.load(0, assemble(src), push_thresh=8, pull_thresh=8, autopush=int(i == 4))
        await ls.ctrl(0b0001, 0b0001)
        for c in range(400):
            op = None
            if c in (60, 61, 200) or (c > 300 and c % 7 == 0):
                op = (RD_RXF, 0, 0, 0)                      # pop only now and then: FIFO full
            elif c in (100, 101, 102, 103, 104, 250):
                op = (WR_TXF, 0, 0, 0x1234 + c)
            elif c % 50 == 3:
                op = (RD_STATUS, 0, 0, 0)
            await ls.cycle(op)
    dut._log.info(f"FIFO edge cases ok, {ls.ncycles} cycles lockstep")


# ============================== Phase 3 protocols ==============================
async def ls_run(ls, eng, feed, cycles, dev=None, rx_eng=None):
    """feed: [(cycle, word)] into engine eng; dev(outs) -> (pins_lo, uio) per cycle."""
    feed, levels, rx = list(feed), [], []
    for cyc in range(cycles):
        outs = ls.last
        pins_lo, uio = dev(outs) if dev else (0, 0)
        op = None
        if feed and feed[0][0] <= cyc and len(ls.model.eng[eng].txf) < 4:
            op = (WR_TXF, eng, 0, feed.pop(0)[1])
        elif rx_eng is not None and ls.model.eng[rx_eng].rxf:
            op = (RD_RXF, rx_eng, 0, 0)
        (uo, _, _), rd = await ls.cycle(op, pins_lo, uio)
        levels.append(uo)
        if op and op[0] == RD_RXF:
            rx.append(rd)
    return levels, rx


def lv_bit(levels, k):
    return [(v >> k) & 1 for v in levels]


@cocotb.test()
async def test_phase3_protocols(dut):
    """DMX512, LIN, Modbus RTU (CRC appended by the engine), Wiegand, DALI, I2S, PWM,
    DShot, Microwire 93C46, quadrature, RC-5: lockstep plus the reference decoders."""
    ls = Lockstep(dut)
    one = dict(out_count=1, set_count=1)

    async def setup(name, eng=0, **cfg):
        await ls.reset()
        await ls.load(eng, prog(name), **cfg)
        await ls.ctrl(1 << eng, 1 << eng)

    await setup("dmx512_tx.asm", clkdiv_int=1, out_base=5, set_base=5, out_shr=1, **one)
    lv, _ = await ls_run(ls, 0, [(0, b) for b in [0, 10, 255, 0x55]], 900)
    assert P.dmx_decode(lv_bit(lv, 0), 4) == [[0, 10, 255, 0x55]]

    await setup("lin_master.asm", clkdiv_int=1, out_base=5, set_base=5, out_shr=1, **one)
    w, f = P.lin_words(0x10, [0x55, 0x93, 0xE5])
    lv, _ = await ls_run(ls, 0, [(0, x) for x in w], 1100)
    assert P.lin_decode(lv_bit(lv, 0), 8) == [f]

    await setup("modbus_rtu_tx.asm", clkdiv_int=1, out_base=5, set_base=5, out_shr=1,
                crc_poly=0x8005, crc_init=0xFFFF, crc_width=16, **one)
    fr = [0x01, 0x03, 0x00, 0x00, 0x00, 0x0A]
    lv, _ = await ls_run(ls, 0, [(0, b) for b in fr], 1300)
    assert [b for b, _ in P.uart_frames(lv_bit(lv, 0), 8, stop=2)] == fr + [0xC5, 0xCD]

    await setup("wiegand_tx.asm", clkdiv_int=1, set_base=5, set_count=2, autopull=1,
                pull_thresh=16)
    bits = P.wiegand26(123, 45678)
    lv, _ = await ls_run(ls, 0, [(0, x) for x in P.wiegand_words(bits)], 26 * 210 + 100)
    assert P.wiegand26_check(P.wiegand_decode(lv_bit(lv, 0), lv_bit(lv, 1))) == (123, 45678)

    await setup("dali_tx.asm", clkdiv_int=1, out_base=5, set_base=5, linecode=3, **one)
    lv, _ = await ls_run(ls, 0, [(0, 0xFF90), (0, 0x0105)], 1000)
    assert P.dali_decode(lv_bit(lv, 0), 8) == [0xFF90, 0x0105]

    await setup("i2s_tx.asm", out_base=5, out_count=1, side_base=6, autopull=1, pull_thresh=16)
    smp = [0x1234, 0xABCD, 0x8001, 0x7FFE]
    lv, _ = await ls_run(ls, 0, [(0, x) for x in [0] + smp + [0, 0]], 300)
    got = P.i2s_decode(lv_bit(lv, 1), lv_bit(lv, 2), lv_bit(lv, 0))
    assert got[:4] == [("L" if i % 2 == 0 else "R", x) for i, x in enumerate(smp)], got

    await setup("pwm.asm", set_base=5, set_count=1)
    lv, _ = await ls_run(ls, 0, [(0, x) for x in (28, 64, 98, 14)], 300)
    runs, cur, n = [], 0, 0
    for v in lv_bit(lv, 0):
        if v == cur:
            n += 1
        else:
            runs.append((cur, n))
            cur, n = v, 1
    assert [n for v, n in runs if v == 1][:2] == [30, 100], runs

    await setup("dshot.asm", set_base=5, set_count=1, autopull=1, pull_thresh=16)
    frames = [P.dshot_frame(1046), P.dshot_frame(48, 1)]
    lv, _ = await ls_run(ls, 0, [(0, frames[0]), (300, frames[1])], 700)
    assert P.dshot_decode(lv_bit(lv, 0), 1) == frames

    await setup("microwire.asm", clkdiv_int=2, side_base=6, out_base=7, out_count=1, in_base=0,
                set_base=8, set_count=1)
    ee = P.EEPROM93C46()
    ee.mem[9] = 0x1D2E
    rd, cmdlen = P.microwire_cmd(0b10, 9)
    words = [(b << 8) | (1 if i == len(rd) - 1 else 0) for i, b in enumerate(rd)]

    def eeprom(outs):
        uo = outs[0]
        ee.step((uo >> 3) & 1, (uo >> 1) & 1, (uo >> 2) & 1)
        return ee.so, 0
    _, rx = await ls_run(ls, 0, [(0, x) for x in words], 600, dev=eeprom, rx_eng=0)
    rbits = [((b & 0xFF) >> (7 - k)) & 1 for b in rx for k in range(8)]
    assert sum(rbits[cmdlen + 1 + k] << (15 - k) for k in range(16)) == 0x1D2E

    await setup("quadrature.asm", in_base=0)
    steps = [1] * 6 + [-1] * 3 + [1, 1]
    wave = P.quad_wave(steps, hold=14)
    it = iter(wave)

    def enc(outs):
        a, b = next(it, wave[-1])
        return a | (b << 1), 0
    _, rx = await ls_run(ls, 0, [], len(wave) + 40, dev=enc, rx_eng=0)
    assert P.quad_count([x & 3 for x in rx]) == sum(steps)
    dut._log.info(f"phase 3 protocols ok, {ls.ncycles} cycles lockstep")


def rand_word(rng, lc_heavy):
    """Random instruction; with lc_heavy, often a line-coded OUT/IN pins, 1 or lc reset."""
    w = rng.getrandbits(16)
    if lc_heavy:
        r = rng.random()
        sd = w & 0x1F00
        if r < 0.25:
            return (3 << 13) | sd | 0x01            # out pins, 1
        if r < 0.50:
            return (2 << 13) | sd | 0x01            # in pins, 1
        if r < 0.55:
            return (7 << 13) | sd | (6 << 5) | rng.getrandbits(1)   # lc reset 0|1
    return w


@cocotb.test()
async def test_random_lockstep(dut):
    """Random programs + random config + random pins + random host traffic on all
    engines; RTL and model must agree on every cycle."""
    seeds = int(os.environ.get("SEEDS", "12"))
    cycles = int(os.environ.get("CYCLES", "3000"))
    ls = Lockstep(dut)
    for seed in range(seeds):
        rng = random.Random(seed)
        await ls.reset()
        lc_heavy = seed % 2 == 1                 # odd seeds: exercise the line coder
        for e in range(N):
            words = [rand_word(rng, lc_heavy) for _ in range(32)]
            for i, w in enumerate(words):
                await ls.cycle((WR_IMEM, e, i, w))
            for r in range(N_CFG_REGS - 1):     # cfg 0..10; ALLOW (11) stays at reset
                v = rng.getrandbits(16)
                if r == 0:
                    v = rng.choice([1, 1, 2, 3])               # keep engines busy
                await ls.cycle((WR_CFG, e, r, v))
        await ls.ctrl(rng.getrandbits(N), (1 << N) - 1)
        pins_lo = uio = 0
        for _ in range(cycles):
            if rng.random() < 0.3:
                pins_lo = rng.getrandbits(5)
            if rng.random() < 0.3:
                uio = rng.getrandbits(8)
            op = None
            r = rng.random()
            e = rng.randrange(N) if rng.random() < 0.95 else rng.randrange(N, 16)  # 5 %: no such engine
            if r < 0.20:
                op = (WR_TXF, e, 0, rng.getrandbits(16))
            elif r < 0.35:
                op = (RD_RXF, e, 0, 0)
            elif r < 0.40:
                op = (RD_DBG, e, rng.randrange(8), 0)
            elif r < 0.42:
                op = (RD_STATUS, 0, 0, 0)
            elif r < 0.43:
                reg = rng.randrange(N_CFG_REGS - 1)    # ALLOW: test_random_pins
                op = (WR_CFG, e, reg, rng.choice([1, 2]) if reg == 0 else rng.getrandbits(16))
            elif r < 0.44:
                op = (WR_IMEM, e, rng.randrange(32), rng.getrandbits(16))
            elif r < 0.445:
                op = (CTRL, 0, 0, (rng.getrandbits(N) << 4) | rng.getrandbits(N))
            elif r < 0.47 and (e >= N or not ls.model.eng[e].enabled):
                op = (STEP, e, 0, 0) if rng.random() < 0.5 else (EXEC, e, 0, rng.getrandbits(16))
            await ls.cycle(op, pins_lo, uio)
        dut._log.info(f"seed {seed}: {cycles} cycles ok")
    dut._log.info(f"random lockstep: {seeds} seeds, {ls.ncycles} cycles total, 0 mismatches")


# ============================== global register block (Step 1) ==============================
# Same scenarios as model/test_global_regs.py; every cycle is also compared RTL vs model
# (pins, FLAGS, ERR, engine state, host read data).
BAD = 1 << ERR_BAD_CMD


async def g_rd(ls, addr):
    _, r = await ls.cycle((RD_GLB, 0, addr, 0))
    return r


async def g_clear_err(ls):
    await ls.cycle((WR_GLB, 0, G_ERR, 0xFFFF))
    assert await g_rd(ls, G_ERR) == 0


async def g_start(ls, eng, src, **fields):
    await ls.load(eng, assemble(src), **fields)
    await ls.ctrl(1 << eng, 1 << eng)


async def g_idle(ls, n):
    for _ in range(n):
        await ls.cycle()


@cocotb.test()
async def test_global_regs_reset_flags_levels(dut):
    """Reset values, not-yet-implemented addresses, FLAGS W1S/W1C, TX/RX levels."""
    ls = Lockstep(dut)
    await ls.reset()
    for a in range(10):
        assert await g_rd(ls, a) == 0, a
    for a in (G_TS_DIV, G_PIN_CONFLICT, G_IRQ, G_IRQ_CFG):
        await ls.cycle((WR_GLB, 0, a, 0xFFFF))
        assert await g_rd(ls, a) == 0
    assert ls.model.err == 0
    await ls.cycle((WR_GLB, 0, G_FLAGS_SET, 0x1A5))
    assert await g_rd(ls, G_FLAGS_SET) == 0xA5 and await g_rd(ls, G_FLAGS_CLR) == 0xA5
    _, r = await ls.cycle((RD_DBG, 0, 6, 0))
    assert r == 0xA5
    await ls.cycle((WR_GLB, 0, G_FLAGS_CLR, 0x81))
    assert ls.model.flags_q == 0x24
    for i in range(4):
        await ls.cycle((WR_TXF, 1, 0, i))
    assert await g_rd(ls, G_TX_LEVEL) == 4 << 4
    await ls.cycle((WR_TXF, 1, 0, 99))                       # 5th push: refused
    assert ls.model.err == 1 << (ERR_TXF_OVF + 1)
    _, st = await ls.cycle((RD_STATUS, 0, 0, 0))
    assert st & (1 << 12)
    await g_clear_err(ls)
    _, r = await ls.cycle((RD_RXF, 2, 0, 0))
    assert r == 0 and ls.model.err == 1 << (ERR_RXF_UDF + 2)
    await g_clear_err(ls)
    await g_start(ls, 2, " push\n push\n push\n.wrap_target\n jmp 3\n.wrap")
    await g_idle(ls, 8)
    assert await g_rd(ls, G_RX_LEVEL) == 3 << 8
    dut._log.info("global registers: reset values, flags, levels, TXF_OVF, RXF_UDF ok")


@cocotb.test()
async def test_global_flag_priority(dut):
    """An engine flag write wins over a host W1S/W1C of the same flag in the same cycle."""
    ls = Lockstep(dut)
    await ls.reset()
    await g_start(ls, 0, ".wrap_target\n flag set 3\n.wrap")
    await g_idle(ls, 3)
    await ls.cycle((WR_GLB, 0, G_FLAGS_CLR, 0x08))
    assert ls.model.flags_q & 0x08
    await ls.ctrl(0, 0b001)
    await ls.reset()
    await g_start(ls, 1, ".wrap_target\n flag clr 3\n.wrap")
    await g_idle(ls, 3)
    await ls.cycle((WR_GLB, 0, G_FLAGS_SET, 0x18))
    assert ls.model.flags_q & 0x18 == 0x10
    dut._log.info("flag priority (host first, engines after) ok")


@cocotb.test()
async def test_global_bad_cmd(dut):
    """Every BAD_CMD condition sets ERR[7]; legal / not-yet-used accesses do not."""
    ls = Lockstep(dut)
    await ls.reset()
    ops = [(12, 0, 0, 0), (15, 0, 0, 0), (WR_CFG, N, 0, 1), (RD_RXF, 15, 0, 0),
           (EXEC, N, 0, 0), (WR_CFG, 0, 12, 1), (WR_CFG, 0, 15, 1), (RD_DBG, 0, 9, 0),
           (RD_DBG, 0, 15, 0), (RD_GLB, 0, 10, 0), (WR_GLB, 0, 15, 0), (WR_GLB, 0, G_TS, 1),
           (WR_GLB, 0, G_TX_LEVEL, 1), (WR_GLB, 0, G_RX_LEVEL, 1)]
    for op in ops:
        await g_clear_err(ls)
        await ls.cycle(op)
        assert ls.model.err == BAD, op
    await g_clear_err(ls)
    for op in [(0, 9, 0, 0), (RD_STATUS, 9, 0, 0), (CTRL, 9, 0, 0), (WR_CFG, 0, 11, 1),
               (RD_DBG, 0, 7, 0), (RD_DBG, 0, 8, 0), (WR_GLB, 0, G_TS_DIV, 3),
               (WR_CFG, 0, 17, 0x55)]:
        await ls.cycle(op)
        assert ls.model.err == 0, op
    assert ls.model.eng[0].regs[1] == 0x55                       # addr[3:0] aliasing
    await ls.cycle((EXEC, 0, 0, 0xC025))                         # set x, 5 (engine disabled)
    _, r = await ls.cycle((RD_DBG, 0, 9, 0))
    assert r == 0                                                # no longer an alias of X
    dut._log.info("BAD_CMD conditions ok")


@cocotb.test()
async def test_global_err_w1c_and_push_drop(dut):
    """ERR W1C with event-wins, read-only bit, PUSH_DROP suppressed by a same-cycle restart,
    SPI abort and status bit 12."""
    ls = Lockstep(dut)
    await ls.reset()
    _, st = await ls.cycle((RD_STATUS, 0, 0, 0))
    assert not st & (1 << 12)
    await ls.cycle(abort=True)
    assert ls.model.err == 1 << ERR_SPI_ABORT
    _, st = await ls.cycle((RD_STATUS, 0, 0, 0))
    assert st & (1 << 12)
    await g_clear_err(ls)

    await g_start(ls, 0, ".wrap_target\n push noblock\n.wrap")    # drops every clock once full
    await g_idle(ls, 10)
    assert ls.model.err == 1 << ERR_PUSH_DROP
    await ls.cycle((WR_GLB, 0, G_ERR, 1 << ERR_PUSH_DROP))         # clear during a drop
    assert ls.model.err == 1 << ERR_PUSH_DROP
    await ls.ctrl(0, 0b001)
    await g_clear_err(ls)

    e = ls.model.eng[0]
    ticks = lambda: e.enabled and e.acc + 256 >= e.clkdiv          # noqa: E731
    await g_start(ls, 0, ".wrap_target\n push noblock\n.wrap", clkdiv_int=8)
    await g_idle(ls, 60)
    while not ticks():
        await ls.cycle()
    await ls.cycle()
    await g_clear_err(ls)
    while not ticks():
        await ls.cycle()
    await ls.ctrl(0b001, 0b001)                                    # restart on the drop tick
    assert not ls.model.err & (1 << ERR_PUSH_DROP)
    dut._log.info("ERR W1C, PUSH_DROP/restart, SPI_ABORT, status bit 12 ok")


@cocotb.test()
async def test_random_global(dut):
    """Constrained random with the Step 1 host traffic added: WR_GLB/RD_GLB to any address,
    invalid commands, invalid engines, SPI abort pulses, on top of random programs."""
    seeds = int(os.environ.get("GSEEDS", "8"))
    cycles = int(os.environ.get("CYCLES", "3000"))
    ls = Lockstep(dut)
    for seed in range(seeds):
        rng = random.Random(1000 + seed)
        await ls.reset()
        for e in range(N):
            for i in range(32):
                await ls.cycle((WR_IMEM, e, i, rand_word(rng, seed % 2 == 1)))
            for r in range(N_CFG_REGS - 1):     # cfg 0..10; ALLOW (11) stays at reset
                v = rng.getrandbits(16) if r else rng.choice([1, 1, 2, 3])
                await ls.cycle((WR_CFG, e, r, v))
        await ls.ctrl((1 << N) - 1, rng.getrandbits(N))
        pins_lo = uio = 0
        for _ in range(cycles):
            if rng.random() < 0.3:
                pins_lo = rng.getrandbits(5)
            if rng.random() < 0.3:
                uio = rng.getrandbits(8)
            e = rng.randrange(N) if rng.random() < 0.9 else rng.randrange(N, 16)
            r = rng.random()
            op = None
            if r < 0.15:
                op = (WR_TXF, e, 0, rng.getrandbits(16))
            elif r < 0.27:
                op = (RD_RXF, e, 0, 0)
            elif r < 0.37:
                op = (RD_GLB, 0, rng.getrandbits(8), 0)
            elif r < 0.45:
                op = (WR_GLB, 0, rng.choice([2, 3, 4, 4, rng.getrandbits(8)]), rng.getrandbits(16))
            elif r < 0.47:
                op = (rng.randrange(12, 16), e, rng.getrandbits(8), rng.getrandbits(16))
            elif r < 0.49:
                op = (RD_DBG, e, rng.getrandbits(8), 0)
            elif r < 0.50:
                op = (RD_STATUS, 0, 0, 0)
            elif r < 0.505:
                op = (CTRL, 0, 0, (rng.getrandbits(N) << 4) | rng.getrandbits(N))
            elif r < 0.52 and (e >= N or not ls.model.eng[e].enabled):
                op = (STEP, e, 0, 0) if rng.random() < 0.5 else (EXEC, e, 0, rng.getrandbits(16))
            await ls.cycle(op, pins_lo, uio, abort=rng.random() < 0.01)
        dut._log.info(f"global seed {seed}: {cycles} cycles ok, ERR={ls.model.err:#06x}")
    dut._log.info(f"random global: {seeds} seeds, {ls.ncycles} cycles total, 0 mismatches")


# ============================== Step 3a: pin ownership ==============================
@cocotb.test()
async def test_pin_scenarios(dut):
    """Replays every scenario of model/test_pin_ownership.py op for op against the RTL. The
    model test asserts the spec (docs/isa.md 9.4); the replay checks the RTL equals the model
    every clock: pins, PIN_CONFLICT, ERR, raw value / OE ownership and stored values of every
    engine, and every host read (RD_DBG 7 / 8, RD_GLB PIN_CONFLICT / ERR)."""
    import test_pin_ownership as T

    class Rec(Chip):
        def __init__(self, n):
            super().__init__(n)
            self.ops = []

        def cycle(self, ui_in=0, uio_in=0, op=None, spi_abort=False):
            self.ops.append(op)
            return super().cycle(ui_in, uio_in, op, spi_abort)

    ls = Lockstep(dut)
    names = [n for n in dir(T) if n.startswith("test_")]
    for name in names:
        rec = []
        orig = T.Chip
        T.Chip = lambda n, rec=rec: rec.append(Rec(n)) or rec[-1]       # noqa: E731
        try:
            getattr(T, name)()                     # asserts the spec on the model
        finally:
            T.Chip = orig
        await ls.reset()
        for op in rec[0].ops:
            await ls.cycle(op)
        dut._log.info(f"{name}: {len(rec[0].ops)} cycles, RTL == model")
    dut._log.info(f"pin scenarios: {len(names)} replayed, 0 mismatches")


class PinCov:
    """Functional cross coverage for pin ownership (G7), sampled from the model every cycle
    (the model is compared with the RTL every cycle, so bins hit in the model are hit in the RTL).
    Each bin counts cycles in which the named combination occurred."""

    def __init__(self):
        self.bins = collections.Counter()

    def hook(self, model):
        self.drv = set()
        orig = model.drive

        def drive(e, *a, **k):
            self.drv.add(e)
            return orig(e, *a, **k)
        model.drive = drive

    def pre(self, m, op):
        self.drv = set()
        self.op = op
        self.own = [m.raw_own(e) | m.raw_own(e, True) for e in range(m.n)]
        self.conf = m.conflicts()
        self.allow = [x.regs[11] & 0x7FFF for x in m.eng]
        self.err = m.err
        self.pc = m.pin_conflict

    def post(self, m):
        b, op = self.bins, self.op
        nconf = m.conflicts()
        for k in range(15):
            if self.conf >> k & 1:
                b[f"conflict.pin{5 + k}"] += 1
        for e in range(min(m.n, 3)):
            if (m.err & ~self.err) >> (ERR_PIN_DENIED + e) & 1:
                b[f"denied.eng{e}"] += 1
        if op is None:
            return
        cmd, eng, addr, data = op
        if cmd == CTRL:
            for e in range(min(m.n, 3)):
                rel, rst = data >> (8 + e) & 1, data >> (4 + e) & 1
                if not rel:
                    continue
                own = "owned" if self.own[e] else "unowned"
                b[f"release.eng{e}.{own}.restart{rst}"] += 1
                if e in self.drv:
                    b[f"release.eng{e}.same_cycle_drive"] += 1
                if (m.err & ~self.err) >> (ERR_PIN_DENIED + e) & 1:
                    b[f"release.eng{e}.with_pin_denied"] += 1
        elif cmd == WR_CFG and addr == 11:
            old, new = self.allow[eng], data & 0x7FFF
            b["allow.write"] += 1
            if old & ~new & self.own[eng]:
                b["allow.revokes_owned_pin"] += 1
            if ~old & new & self.own[eng]:
                b["allow.grants_owned_pin"] += 1
            if nconf & ~self.conf:
                b["allow.creates_conflict"] += 1
            if self.conf & ~nconf:
                b["allow.removes_conflict"] += 1
        elif cmd == WR_GLB and addr == G_PIN_CONFLICT:
            clr = data & 0x7FFF
            b["conflict_w1c"] += 1
            if clr & self.pc:
                b["conflict_w1c.clears_set_bit"] += 1
            if clr & self.conf:
                b["conflict_w1c.vs_present_conflict"] += 1        # event wins: bit stays set
                assert m.pin_conflict & clr & self.conf == clr & self.conf
            if clr & self.pc & ~self.conf:
                b["conflict_w1c.clears_stale_bit"] += 1
        elif cmd == WR_GLB and addr == G_ERR:
            b["err_w1c"] += 1
            dn = (data >> ERR_PIN_DENIED) & 7
            if dn & (m.err >> ERR_PIN_DENIED) & 7:
                b["err_w1c.pin_denied_same_cycle_event"] += 1     # event wins over the clear
            if dn & (self.err >> ERR_PIN_DENIED) & ~(m.err >> ERR_PIN_DENIED) & 7:
                b["err_w1c.pin_denied_cleared"] += 1
        elif cmd == EXEC and eng < 3 and (m.err & ~self.err) >> (ERR_PIN_DENIED + eng) & 1:
            b["exec_drive.pin_denied"] += 1

    def required(self, n):
        """Bins every run must hit. release.engX.with_pin_denied is rare in random stimulus
        (a few hits per run, not on every engine), so one hit on any engine is required; the
        per-engine case is directed in model/test_pin_ownership.py test_denied_on_release_cycle."""
        req = [f"conflict.pin{p}" for p in range(5, 20)]
        req += ["allow.write", "allow.revokes_owned_pin", "allow.grants_owned_pin",
                "allow.creates_conflict", "allow.removes_conflict", "conflict_w1c",
                "conflict_w1c.clears_set_bit", "conflict_w1c.clears_stale_bit",
                "conflict_w1c.vs_present_conflict", "err_w1c", "err_w1c.pin_denied_cleared",
                "err_w1c.pin_denied_same_cycle_event", "exec_drive.pin_denied"]
        for e in range(min(n, 3)):
            req += [f"denied.eng{e}", f"release.eng{e}.same_cycle_drive"]
            req += [f"release.eng{e}.{o}.restart{r}" for o in ("owned", "unowned") for r in (0, 1)]
        return req

    def report(self, log, n, path=None):
        for k in sorted(self.bins):
            log.info(f"  cov {k:45s} {self.bins[k]}")
        if path:
            with open(path, "w") as f:
                json.dump(dict(sorted(self.bins.items())), f, indent=1)
        miss = [k for k in self.required(n) if not self.bins[k]]
        if not any(self.bins[f"release.eng{e}.with_pin_denied"] for e in range(min(n, 3))):
            miss.append("release.eng*.with_pin_denied")
        assert not miss, f"cross coverage holes: {miss}"
        log.info(f"cross coverage: {len(self.required(n)) + 1} required bins hit")


@cocotb.test()
async def test_random_pins(dut):
    """Constrained random aimed at pin ownership: random programs on all engines with random
    pin bases, random ALLOW writes, releases (alone and with restart / enable changes),
    PIN_CONFLICT / ERR W1C, raw ownership reads, EXEC drives on disabled engines."""
    seeds = int(os.environ.get("PSEEDS", "8"))
    cycles = int(os.environ.get("CYCLES", "3000"))
    ls = Lockstep(dut)
    cov = PinCov()
    for seed in range(seeds):
        rng = random.Random(3000 + seed)
        await ls.reset()
        cov.hook(ls.model)
        for e in range(N):
            for i in range(32):
                await ls.cycle((WR_IMEM, e, i, rand_word(rng, seed % 2 == 1)))
            for r in range(N_CFG_REGS - 1):
                v = rng.getrandbits(16) if r else rng.choice([1, 1, 2, 3])
                await ls.cycle((WR_CFG, e, r, v))
        await ls.ctrl((1 << N) - 1, rng.getrandbits(N))
        pins_lo = uio = 0
        for _ in range(cycles):
            if rng.random() < 0.3:
                pins_lo = rng.getrandbits(5)
            if rng.random() < 0.3:
                uio = rng.getrandbits(8)
            e = rng.randrange(N)
            r = rng.random()
            op = None
            if r < 0.06:
                mask = rng.choice([0x7FFF, 0, rng.getrandbits(15), 0x7FFF ^ (1 << rng.randrange(15))])
                op = (WR_CFG, e, 11, mask | (rng.getrandbits(1) << 15))
            elif r < 0.09:
                op = (CTRL, 0, 0, (rng.getrandbits(3) << 8) | (rng.getrandbits(N) << 4)
                      | rng.getrandbits(N))
            elif r < 0.11:
                en = sum(int(x.enabled) << i for i, x in enumerate(ls.model.eng))
                op = (CTRL, 0, 0, (rng.getrandbits(3) << 8) | en)              # release only
            elif r < 0.16:
                op = (WR_GLB, 0, rng.choice([5, 5, 4]), rng.getrandbits(16))
            elif r < 0.22:
                op = (RD_DBG, e, rng.choice([7, 8]), 0)
            elif r < 0.26:
                op = (RD_GLB, 0, rng.choice([4, 5]), 0)
            elif r < 0.32:
                op = (WR_TXF, e, 0, rng.getrandbits(16))
            elif r < 0.36:
                op = (RD_RXF, e, 0, 0)
            elif r < 0.40 and not ls.model.eng[e].enabled:
                op = (EXEC, e, 0, rand_word(rng, False))
            elif r < 0.42:
                op = (WR_CFG, e, rng.choice([2, 3, 4]), rng.getrandbits(16))   # pin bases
            cov.pre(ls.model, op)
            await ls.cycle(op, pins_lo, uio)
            cov.post(ls.model)
        m = ls.model
        dut._log.info(f"pin seed {seed}: {cycles} cycles ok, PIN_CONFLICT={m.pin_conflict:#06x} "
                      f"ERR={m.err_value():#06x}")
    dut._log.info(f"random pins: {seeds} seeds, {ls.ncycles} cycles total, 0 mismatches")
    cov.report(dut._log, N, os.environ.get("PIN_COV_JSON", f"pin_cov_n{N}.json"))


@cocotb.test()
async def test_exec_step_enabled_bad_cmd(dut):
    """EXEC / STEP to an enabled engine (host rule violation): BAD_CMD is set and the
    command still executes (docs/isa.md section 9, frozen spec 5.3). RTL and model compared
    every clock, including the divider and delay state across the illegal command."""
    ls = Lockstep(dut)
    BADM = 1 << ERR_BAD_CMD
    for clkdiv, frac in ((1, 0), (3, 0), (2, 128)):
        await ls.reset()
        await ls.load(0, assemble(".wrap_target\n set x, 3 [2]\n jmp x--, 1\n nop [1]\n.wrap"),
                      clkdiv_int=clkdiv, clkdiv_frac=frac)
        await ls.load(1, assemble(".wrap_target\n push noblock\n in pins, 4 [3]\n.wrap"),
                      clkdiv_int=clkdiv, clkdiv_frac=frac)
        await ls.ctrl(0b011, 0b011)
        for k in range(24):
            await ls.cycle(pins_lo=k & 31)
            if k % 3 == 0:
                op = (EXEC, k % 2, 0, rand_word(random.Random(k), False) & 0xBFFF) \
                    if k % 6 == 0 else (STEP, k % 2, 0, 0)
                await ls.cycle(op)
                assert ls.model.err & BADM, op
                await ls.cycle((WR_GLB, 0, G_ERR, 0xFFFF))
        await ls.cycle((EXEC, 2, 0, 0xC025))                          # engine 2 disabled: legal
        assert not ls.model.err & BADM
    dut._log.info("EXEC/STEP to enabled engines: BAD_CMD set, command executes, RTL == model")


@cocotb.test()
async def test_random_exec_enabled(dut):
    """Constrained random: random programs with random (fractional) dividers on all engines,
    and EXEC / STEP sent to engines whether enabled or not (enabled: BAD_CMD and the command
    executes; the divider keeps counting). RTL == model every clock."""
    seeds = int(os.environ.get("XSEEDS", "8"))
    cycles = int(os.environ.get("CYCLES", "3000"))
    ls = Lockstep(dut)
    for seed in range(seeds):
        rng = random.Random(5000 + seed)
        await ls.reset()
        for e in range(N):
            for i in range(32):
                await ls.cycle((WR_IMEM, e, i, rand_word(rng, seed % 2 == 1)))
            for r in range(N_CFG_REGS - 1):
                v = rng.getrandbits(16) if r else rng.choice([1, 2, 3, 5])
                await ls.cycle((WR_CFG, e, r, v))
        await ls.ctrl((1 << N) - 1, rng.getrandbits(N))
        pins_lo = uio = 0
        for _ in range(cycles):
            if rng.random() < 0.3:
                pins_lo = rng.getrandbits(5)
            if rng.random() < 0.3:
                uio = rng.getrandbits(8)
            e = rng.randrange(N)
            r = rng.random()
            op = None
            if r < 0.08:
                op = (EXEC, e, 0, rng.getrandbits(16))
            elif r < 0.14:
                op = (STEP, e, 0, 0)
            elif r < 0.17:
                op = (CTRL, 0, 0, (rng.getrandbits(N) << 4) | rng.getrandbits(N))
            elif r < 0.22:
                op = (WR_GLB, 0, 4, 0xFFFF)
            elif r < 0.30:
                op = (WR_TXF, e, 0, rng.getrandbits(16))
            elif r < 0.38:
                op = (RD_RXF, e, 0, 0)
            await ls.cycle(op, pins_lo, uio)
        dut._log.info(f"exec-enabled seed {seed}: {cycles} cycles ok")
    dut._log.info(f"random EXEC/STEP to enabled engines: {seeds} seeds, {ls.ncycles} cycles, 0 mismatches")


@cocotb.test()
async def test_release_only_engines_0_to_2(dut):
    """CTRL[10:8] release engines 0..2 only: with N = 4 (non-silicon build), CTRL[11] and the
    other reserved CTRL bits release nothing; RTL == model every clock."""
    ls = Lockstep(dut)
    await ls.reset()
    for e in range(N):
        await ls.cycle((WR_CFG, e, 3, (12 + e) | (1 << 5)))            # SET_BASE 12+e, 1 pin
        await ls.cycle((EXEC, e, 0, 0xC001))                             # set pins, 1
    own = [ls.model.raw_own(e) for e in range(N)]
    for data in (1 << 11, 0xF000, 1 << 11 | 1 << 7):        # no enable: IMEM never written
        await ls.cycle((CTRL, 0, 0, data))
        await ls.cycle()
        assert [ls.model.raw_own(e) for e in range(N)] == own, hex(data)
    await ls.cycle((CTRL, 0, 0, 0b111 << 8))
    await ls.cycle()
    assert [ls.model.raw_own(e) for e in range(min(N, 3))] == [0] * min(N, 3)
    if N > 3:
        assert ls.model.raw_own(3) == own[3]                             # engine 3 keeps its pin
    dut._log.info(f"release limited to engines 0..2 (N = {N})")


@cocotb.test()
async def test_push_drop_per_engine(dut):
    """PUSH_DROP for every engine: engine k (k < 3) sets only ERR[8+k]; a restart of engine k
    on its drop tick suppresses ERR[8+k]; a restart of a different engine on that tick does not;
    with N = 4, a drop on engine 3 sets no ERR bit. RTL == model every clock."""
    ls = Lockstep(dut)
    await ls.reset()
    prog = ".wrap_target\n push noblock\n.wrap"
    for k in range(N):
        await g_clear_err(ls)
        await g_start(ls, k, prog)
        await g_idle(ls, 10)                                      # RX FIFO full, drops every clock
        exp = 1 << (ERR_PUSH_DROP + k) if k < 3 else 0
        assert ls.model.err == exp, (k, hex(ls.model.err))
        await ls.ctrl(0)
        await g_idle(ls, 2)
        await g_clear_err(ls)
        # restart on the drop tick: own engine suppresses, another engine does not
        for other in sorted({k, (k + 1) % N}):
            e = ls.model.eng[k]
            ticks = lambda: e.enabled and e.acc + 256 >= e.clkdiv  # noqa: E731
            await g_start(ls, k, prog, clkdiv_int=8)
            await g_idle(ls, 60)
            await ls.ctrl(0)                                      # stop, then clear the drop history
            await g_idle(ls, 2)
            await g_clear_err(ls)
            await ls.ctrl(1 << k)                                 # resume without restart: FIFO still full
            while not ticks():
                await ls.cycle()
            await ls.ctrl(1 << k, 1 << other)                     # restart 'other' (kept disabled) on k's drop tick
            await ls.cycle()
            got = bool(ls.model.err & (1 << (ERR_PUSH_DROP + k))) if k < 3 else False
            assert got == (k < 3 and other != k), (k, other, hex(ls.model.err))
            await ls.ctrl(0)
            await g_idle(ls, 2)
    dut._log.info(f"PUSH_DROP per engine ok (N = {N})")
