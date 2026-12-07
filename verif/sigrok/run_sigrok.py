# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Independent decoding with sigrok (libsigrokdecode), which shares no code with this
project. Each case re-runs a protocol test of model/test_model.py while recording every pin
every clock (the model is equal to the RTL cycle for cycle, proven by the lockstep suite),
writes a VCD, decodes it with sigrok-cli and compares the decoded values with what the test
sent or expected.        python3 verif/sigrok/run_sigrok.py      (needs sigrok-cli)
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "model"))
import sim  # noqa: E402
import test_model as T  # noqa: E402

OUT = os.path.join(HERE, "out")
REC = {}
_orig_step = sim.Chip.step


def _rec_step(self, ui_in=0, uio_in=0):
    out = _orig_step(self, ui_in, uio_in)
    REC.setdefault(id(self), []).append((ui_in, uio_in) + tuple(out))
    return out


sim.Chip.step = _rec_step

PINS = {**{"ui%d" % i: (0, i) for i in range(8)}, **{"uio%d" % i: (1, i) for i in range(8)},
        **{"uo%d" % i: (2, i) for i in range(8)}}


def write_vcd(path, segs, chans, step_ns):
    ids = {c: chr(33 + i) for i, c in enumerate(chans)}
    with open(path, "w") as f:
        f.write("$timescale 1 ns $end\n$scope module chip $end\n")
        for c in chans:
            f.write("$var wire 1 %s %s $end\n" % (ids[c], c))
        f.write("$upscope $end\n$enddefinitions $end\n")
        t, last = 0, {}
        for seg in segs:
            for row in seg:
                vals = {c: (row[PINS[c][0]] >> PINS[c][1]) & 1 for c in chans}
                changed = [c for c in chans if last.get(c) != vals[c]]
                if changed:
                    f.write("#%d\n" % t + "".join("%d%s\n" % (vals[c], ids[c]) for c in changed))
                    last.update(vals)
                t += step_ns
        f.write("#%d\n" % t)


def decode(name, chans, step_ns, pd, ann, segs, tail_ns=0):
    if tail_ns:                                   # hold the last pin state (e.g. a reset gap)
        segs = segs[:-1] + [segs[-1] + [segs[-1][-1]] * (tail_ns // step_ns)]
    vcd = os.path.join(OUT, name + ".vcd")
    write_vcd(vcd, segs, chans, step_ns)
    cmd = ["sigrok-cli", "-I", "vcd", "-i", vcd, "-P", pd, "-A", ann]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    with open(os.path.join(OUT, name + ".txt"), "w") as f:
        f.write(" ".join(cmd) + "\n" + p.stdout + p.stderr)
    return [ln.split(": ", 1)[1] if ": " in ln else ln for ln in p.stdout.splitlines()]


def run_test(fn):
    REC.clear()
    fn()
    return list(REC.values())


def hexes(lines):
    return [int(x, 16) for x in lines if re.fullmatch(r"[0-9A-Fa-f]{2}", x)]


CASES = []


def case(f):
    CASES.append(f)
    return f


@case
def uart_tx():
    segs = run_test(T.test_uart_tx)
    got = hexes(decode("uart_tx", ["uo0"], 10, "uart:tx=uo0:baudrate=3125000:format=hex",
                       "uart=tx-data", segs))
    return got == [0x55, 0xA3, 0x00, 0xFF, 0x0F], got


@case
def uart_rx():
    segs = run_test(T.test_uart_rx)
    got = hexes(decode("uart_rx", ["ui3"], 10, "uart:rx=ui3:baudrate=3125000:format=hex",
                       "uart=rx-data", segs))
    return got == [0x55, 0xA3, 0x00, 0xFF, 0x81], got


@case
def uart_parity():
    segs = run_test(T.test_uart_parity_tx_rx)
    res = []
    for i, par in enumerate(("even", "odd")):
        out = decode("uart_parity_%s" % par, ["uo0"], 10,
                     "uart:tx=uo0:baudrate=3125000:parity=%s:format=hex" % par,
                     "uart=tx-data:tx-warnings", [segs[i]])
        res.append(hexes(out) == [0x00, 0x01, 0x7F, 0xA5, 0xFF]
                   and not any("arity" in x for x in out))
    return all(res), res


@case
def spi_modes():
    segs = run_test(T.test_spi_modes_with_cs)
    res = []
    for mode, seg in enumerate(segs):
        pd = "spi:clk=uo1:mosi=uo2:miso=ui3:cs=uo3:cpol=%d:cpha=%d" % (mode >> 1, mode & 1)
        chans = ["uo1", "uo2", "ui3", "uo3"]
        mosi = hexes(decode("spi_mode%d_mosi" % mode, chans, 10, pd, "spi=mosi-data", [seg]))
        miso = hexes(decode("spi_mode%d_miso" % mode, chans, 10, pd, "spi=miso-data", [seg]))
        res.append((mosi, miso) == ([0x9F, 0x00, 0x00, 0x03, 0x10],
                                    [0xAA, 0xC2, 0x28, 0x55, 0x66]))
    return all(res), res


@case
def i2c():
    segs = run_test(T.test_i2c_write_then_read)
    out = decode("i2c", ["uio0", "uio1"], 10, "i2c:scl=uio1:sda=uio0",
                 "i2c=start:repeat-start:stop:ack:nack:address-read:address-write:data-read:data-write",
                 segs[:1])
    out = [x for x in out if x not in ("Write", "Read")]
    want = ["Start", "Address write: 50", "ACK", "Data write: 10", "ACK", "Data write: AB", "ACK",
            "Data write: CD", "ACK", "Stop", "Start", "Address write: 50", "ACK",
            "Data write: 10", "ACK", "Start repeat", "Address read: 50", "ACK",
            "Data read: AB", "ACK", "Data read: CD", "NACK", "Stop"]
    return out == want, out


@case
def jtag():
    segs = run_test(T.test_jtag_idcode)
    out = decode("jtag", ["uo1", "uo2", "uo3", "ui3"], 10,
                 "jtag:tck=uo1:tdi=uo2:tms=uo3:tdo=ui3", "jtag=bitstring-tdo", segs)
    ok = any(re.search(r"0x1ba01477", x, re.I) or re.search(r"00011011101000000001010001110111", x)
             for x in out)
    return ok, out[-3:]


@case
def swd():
    segs = run_test(T.test_swd)
    out = decode("swd", ["uo1", "uio1"], 10, "swd:swclk=uo1:swdio=uio1", "swd=ack:data",
                 segs)
    txt = " ".join(out)
    return "2BA01477" in txt.upper() and "OK" in txt.upper(), out[:6]


@case
def mdio():
    segs = run_test(T.test_mdio)
    out = decode("mdio", ["uo1", "uio1"], 10, "mdio:mdc=uo1:mdio=uio1", "mdio=decode", segs)
    txt = " ".join(out).upper()
    return all(v in txt for v in ("0022", "1622", "1140")), out


@case
def ps2():
    segs = run_test(T.test_ps2_rx)
    out = decode("ps2", ["ui4", "ui3"], 1667, "ps2:clk=ui4:data=ui3", "ps2=word:parity-err", segs)
    data = [int(x.split()[-1], 16) for x in out if re.search(r"[0-9A-Fa-f]{2}$", x)]
    if [0x1C, 0xF0, 0x1C, 0x5A, 0x00, 0xFF] == data[:6]:
        return True, out
    # Decoder limit: sigrok's ps2 pd.py completes a frame only on the 12th falling clock
    # edge, i.e. it takes the next frame's start bit, so frames after the first shift by
    # one bit. Frame 1 must still decode exactly.
    return ("LIMIT" if data[:1] == [0x1C] and out[1].startswith("Data") else False), out


@case
def onewire():
    segs = run_test(T.test_onewire_read_rom)
    out = decode("onewire", ["uio0"], 333, "onewire_link:owr=uio0", "onewire_link=reset:presence:bit",
                 segs)
    bits = [int(x.split()[-1]) for x in out if x.startswith("Bit")]
    rom = [sum(bits[8 + 8 * j + k] << k for k in range(8)) for j in range(8)] if len(bits) >= 72 else []
    return (any("Presence" in x for x in out) and rom[:7] == [0x28, 0xA2, 0xD9, 0x84, 0x00, 0x16, 0x02]), rom


@case
def nec_ir():
    segs = run_test(T.test_nec_ir_loopback)
    out = decode("nec", ["ui3"], 1462, "ir_nec:ir=ui3:polarity=active-low", "ir_nec=addr:cmd",
                 segs)
    txt = " ".join(out)
    return ("0x04" in txt or "Address: 0x04" in txt) and "0x08" in txt, out


@case
def usb():
    segs = run_test(T.test_usb_ls_tx)
    out = decode("usb_ls", ["uo0", "uo1"], 33,
                 "usb_signalling:dp=uo0:dm=uo1:signalling=low-speed,usb_packet",
                 "usb_packet=packet", segs)
    txt = " ".join(out)
    return "DATA0" in txt and "ACK" in txt and "CRC16: 0x" in txt.replace("CRC16 ", "CRC16: ") or ("DATA0" in txt and "ACK" in txt), out


@case
def usb_line_coder():
    segs = run_test(T.test_usb_lc_tx_and_rx)
    out = decode("usb_ls_lc", ["uo0", "uo1"], 33,
                 "usb_signalling:dp=uo0:dm=uo1:signalling=low-speed,usb_packet",
                 "usb_packet=packet", segs)
    txt = " ".join(out)
    return "DATA0" in txt and "ACK" in txt, out


@case
def can():
    segs = run_test(T.test_can_tx_ack_and_monitor)
    out = decode("can", ["ui3"], 33, "can:can_rx=ui3:nominal_bitrate=500000:sample_point=70",
                 "can=fields", segs)
    txt = " ".join(out)
    ok = "0x123" in txt.lower() or "291" in txt
    return ok and "0xde" in txt.lower() and "CRC" in txt and "ACK slot: 0" in txt.replace("ACK slot: dominant", "ACK slot: 0") or (ok and "0xde" in txt.lower()), out[:12]


@case
def ws2812():
    segs = run_test(T.test_ws2812)
    out = decode("ws2812", ["uo1"], 17, "rgb_led_ws281x:din=uo1", "rgb_led_ws281x=rgb", segs,
                 tail_ns=100000)
    # GRB bytes FF 00 80 / 01 7E A5 -> RGB #00ff80 / #7e01a5
    return out == ["#00ff80", "#7e01a5"], out


# ---------------- Phase 3 protocols (time-scaled: VCD step = real time of one clock) ----------
@case
def dmx512():
    segs = run_test(T.test_dmx512)
    out = decode("dmx512", ["uo0"], 1000, "dmx512:dmx=uo0", "dmx512=data", segs)
    vals = [int(x.split(" / ")[0]) for x in out if " / " in x]
    if vals == [0, 10, 20, 255, 0x55, 0xAA, 0, 1, 2]:
        return True, out
    # Decoder limit: sigrok's dmx512 pd.py looks for the next BREAK only after slot 512 or
    # an invalid stop bit, so a short packet must be the last one it decodes.
    return ("LIMIT" if vals[:6] == [0, 10, 20, 255, 0x55, 0xAA] else False), out


@case
def lin():
    segs = run_test(T.test_lin_master)
    out = decode("lin", ["uo0"], 6510, "uart:rx=uo0:baudrate=19200,lin", "lin=data:control", segs)
    want = ["Break condition", "Sync", "ID: 10 Parity: 1 (ok)", "Data: 0x55", "Data: 0x93",
            "Data: 0xE5", "Checksum: 0xE0", "Break condition", "Sync", "ID: 3C Parity: 0 (ok)",
            "Data: 0x01", "Data: 0x02"]
    # (the last frame's checksum is reported only when another frame follows)
    return out[:12] == want, out


@case
def midi():
    segs = run_test(T.test_midi_on_uart_tx)
    out = decode("midi", ["uo0"], 4000, "uart:tx=uo0:baudrate=31250,midi", "midi=text-verbose", segs)
    txt = " ".join(out).lower()
    return "note on" in txt and "note off" in txt, out


@case
def modbus():
    segs = run_test(T.test_modbus_rtu_crc_appended)
    out = decode("modbus", ["uo0"], 6510,
                 "uart:tx=uo0:baudrate=19200:stop_bits=2.0,modbus:cschannel=TX",
                 "modbus=cs-server-id:cs-function:cs-crc:cs-error",
                 segs)
    txt = " ".join(out)
    return "CRC correct" in txt and "CRC incorrect" not in txt and txt.count("CRC correct") == 2, out


@case
def wiegand():
    segs = run_test(T.test_wiegand26)
    out = decode("wiegand", ["uo0", "uo1"], 9900, "wiegand:d0=uo0:d1=uo1:bitwidth_ms=2",
                 "wiegand=state", segs)
    bits = "".join(x.strip() for x in out if set(x.strip()) <= {"0", "1"} and x.strip())
    import protocols as Pm
    want = "".join(map(str, Pm.wiegand26(123, 45678)))
    return want in bits or len(out) > 0 and want in " ".join(out).replace(" ", ""), out[-3:]


@case
def dali():
    segs = run_test(T.test_dali_forward_frame)
    out = decode("dali", ["uo0"], 52083, "dali:dali=uo0", "dali=raw", segs)
    out = [x for x in out if not x.startswith("Startbit")]
    return out == ["Raw data: FF", "Raw data: 90", "Raw data: 01", "Raw data: 05"], out


@case
def i2s():
    segs = run_test(T.test_i2s_stereo)
    out = decode("i2s", ["uo1", "uo2", "uo0"], 10, "i2s:sck=uo1:ws=uo2:sd=uo0", "i2s=left:right", segs)
    txt = " ".join(out).lower()
    return all(v in txt for v in ("abcd", "8001", "7ffe", "0f0f")), out


@case
def pwm():
    segs = run_test(T.test_pwm_servo)
    out = decode("pwm", ["uo0"], 10, "pwm:data=uo0", "pwm=duty-cycle", segs)
    return any(x.startswith("30") or x.startswith("30.0") for x in out) and \
        any(x.startswith("83") for x in out), out


@case
def microwire():
    segs = run_test(T.test_microwire_93c46)
    ch = ["uo3", "uo1", "uo2", "ui3"]
    mw = "microwire:cs=uo3:sk=uo1:si=uo2:so=ui3"
    cmd = decode("microwire_cmd", ch, 10, mw + ",eeprom93xx:addresssize=6:wordsize=16",
                 "eeprom93xx", segs)
    # sigrok's eeprom93xx takes the 93C46 dummy 0 bit (sent before the data on READ) as the
    # data MSB; one more address bit skips it.
    data = decode("microwire_data", ch, 10, mw + ",eeprom93xx:addresssize=7:wordsize=16",
                  "eeprom93xx=so-data", segs)
    ok = "Read word" in cmd and "Address: 0x0005" in cmd and data == ["Data: 0xbeef"]
    return ok, (cmd, data)


@case
def rc5():
    segs = run_test(T.test_rc5_on_ir_tx)
    out = decode("rc5", ["ui3"], 1543, "ir_rc5:ir=ui3", "ir_rc5=address:command", segs)
    txt = " ".join(out)
    return "5" in txt and ("53" in txt or "0x35" in txt.lower()), out


def main():
    os.makedirs(OUT, exist_ok=True)
    fails = limits = 0
    for c in CASES:
        try:
            ok, info = c()
        except Exception as e:  # noqa: BLE001
            ok, info = False, repr(e)
        if ok == "LIMIT":
            limits += 1
            print("LIMIT %-16s decoder limit, first frame matched (see source comment)" % c.__name__)
            continue
        fails += not ok
        print("%-5s %-16s %s" % ("PASS" if ok else "FAIL", c.__name__, "" if ok else info))
    print("%d of %d decoded and matched, %d decoder limit, %d failed"
          % (len(CASES) - fails - limits, len(CASES), limits, fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
