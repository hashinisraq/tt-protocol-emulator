# Flexibility trial (pre-registered)

The claim of this project is that the chip can run protocols that nobody planned for. A list
of protocols chosen by the author proves little: the author knows what the hardware is good
at. This trial removes the choice. The protocols are drawn at random from a list that was
fixed and published before the draw, using a public random value that nobody controls, after
the design is frozen. Every result is published, failures included.

## What is fixed now (before the draw)

1. **The candidate list**: [verif/flexibility/candidates.txt](../verif/flexibility/candidates.txt),
   20 protocols that have no program in `programs/` today. Its git commit date is the proof
   that it existed before the draw, and `draw.py` hashes the list into the draw, so changing
   it afterwards changes the result.
2. **The draw method**: [verif/flexibility/draw.py](../verif/flexibility/draw.py). Input: the
   randomness of one round of the public [drand](https://drand.love) beacon (League of
   Entropy, `quicknet` chain). Output: 3 protocols. Anyone can rerun it.
3. **The round**: the first `quicknet` round whose timestamp is at or after
   **2027-01-15 18:00:00 UTC**, which is after the design freeze. Its round number, its
   randomness and the link used are recorded in the results table below.
4. **The rules** (below).

## Rules

- **Hardware frozen.** The RTL and the GDS are the submitted ones; no change of any kind.
  Only a program (`programs/*.asm`), a config and host code may be written.
- **Sources.** Only the public specification or datasheet of the protocol. No existing
  implementation for another programmable I/O block is copied.
- **Time limit.** 4 hours of work per protocol, from reading the spec to a passing check,
  measured and reported.
- **Check written first.** For each protocol an independent reference (a decoder or device
  model in `model/protocols.py`, or a sigrok decoder where one exists) is written or chosen
  before the program, so the program cannot shape its own test.
- **Same flow as every other protocol.** Model test, RTL lockstep test, and the sigrok check
  where a decoder exists.
- **Grading**, decided now:
  - **Pass**: the whole protocol as described in the candidate line runs on the engines.
  - **Pass with host help**: it works, but a part that is not time critical (a checksum, a
    lookup) is done by the host, as for USB CRC16 today. The split is described.
  - **Partial**: only a stated subset works (for example TX but not RX); the missing part and
    the reason are written down.
  - **Fail**: does not work within the rules; the reason is written down (which hardware
    limit, what would have fixed it).
- **No redraw.** A drawn protocol is not swapped for an easier one. If one turns out to be
  impossible, that is the result.

## Reproduce the draw

```bash
python3 verif/flexibility/draw.py <randomness hex of the round> 3
```

## Results

Filled in after the draw. Each line links to the program, the test and the time log.

| Drawn | Protocol | Result | Instr. | Time | Notes |
|---|---|---|---|---|---|
| round: _pending_ | | | | | |
