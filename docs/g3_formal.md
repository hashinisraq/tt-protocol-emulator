# G3: compatibility miter, host-bus properties, structural host-bus check

Status: G3 reviewed Dec 12. C1, C2, C4 and C5 accepted as resolved below; F_H_STABLE stays
PROPOSED (C3). Frozen decisions used (relayed from the spec owner, Dec 12): spec 6.1 compares the Step 3a core
with the approved Step 1 core; the host-bus properties F_HOST_ONE, F_HV_PULSE, F_H_STABLE and
F_HOST_EXCL; the structural check of the top-level host bus. Items whose exact frozen text was
not recovered are marked PROPOSED and listed under "Clarifications".

References: Step 1 = tag `step1-approved` (d176db7). Step 3a RTL = da51205 (unchanged on
`m2-closure`). Tools: Yosys 0.71 (git b4c586fd3, YoWASP build), yosys-smtbmc, Z3 5.5.0. The
equivalence uses Yosys' built-in SAT solver (ezSAT/MiniSat), not Z3; the BMC and k-induction
proofs use Z3.

## 1. Compatibility (spec 6.1)

### Method: unbounded sequential equivalence

`verif/formal/compat/equiv_compat.sh` (also run by `verif/formal/run_formal.sh`).

- `compat_gold` wraps the Step 1 core (`pe_core_s1` / `pe_engine_s1`, renamed copies of the
  tagged files; `gen_step1.sh` regenerates them and checks they match the tag). `compat_gate`
  wraps the Step 3a core. N = 3.
- Both wrappers contain the same input sanitizer `compat_san`. A host transaction outside the
  6.1 constraints becomes "no transaction". On every input sequence that meets the constraints
  the sanitizer is the identity, so equality of the wrappers on all sequences implies equality
  on the constrained sequences.
- Each wrapper exposes only the compared outputs.
- Both designs are flattened and every net is matched by name (`equiv_make`). Then
  `equiv_simple -seq 4`, `equiv_induct -seq 4`, `equiv_status -assert`.
- `compat_gold` names the Step 3a-only ALLOW registers with their reset value 0x7FFF, so they
  are paired too. The proof therefore also shows that ALLOW stays 0x7FFF under the constraints.

Constraints (sanitizer), as frozen:

| Constraint | Implementation |
|---|---|
| Commands 10 and 11 absent | `h_cmd != 10 && h_cmd != 11` |
| CTRL[10:8] = 0 | `!(h_cmd == 6 && h_data[10:8] != 0)` |
| WR_CFG address != 11 | `!(h_cmd == 2 && h_addr[3:0] == 11)`: the effective decoded register address, so every alias (0x0B, 0x1B, ..., 0x9B, ..., 0xFB) is excluded (C1) |
| RD_DBG address <= 6 | `!(h_cmd == 9 && h_addr[3:0] > 6)`: decoded address, aliases included (C1) |
| No IN source 7 | no WR_IMEM / EXEC word with op 010 and args[7:5] = 7 |
| No PUSH bit 4 | no WR_IMEM / EXEC word with op 100, dir 0 (PUSH) and args[4] = 1 |
| CMD 12..15, ENG >= 3 | unconstrained |

No other host rule is assumed: EXEC / STEP to an enabled engine, `h_abort` and the pins are
free.

Compared outputs:

| Output | Compared |
|---|---|
| `uo_out[6:0]`, `uio_out`, `uio_oe` | every cycle, all bits |
| `status[11:0]` | every cycle |
| `h_rdata` | RD_RXF and RD_DBG (decoded address <= 6): all 16 bits; RD_STATUS: bits 11:0 only (C2: bit 12, ERR_ANY, is new Step 3a behaviour outside the Step 1 contract); other cycles: not compared |

Not part of the contract: ERR and its bits 11..14, status bit 12 and up, RD_DBG 7 / 8,
PIN_CONFLICT.

Net-matching exclusions (`compat/blacklist.txt`): `status`, `u_core.h_status`,
`u_core.status_w`, `rdata` and `u_core.h_rdata`. These are the internal status words and the raw
read data. Their bit 12 is ERR_ANY, which in Step 3a includes CONFLICT_ANY. Without the
exclusion, exactly these bit-12 nets are the only unproven cells (3, then 2). The compared
outputs `st` and `rd` are still matched and proven. The script checks that every wrapper
output is compared through an `$equiv` cell.

### Result

| Check | Result |
|---|---|
| `equiv_compat.sh 4` | PASS: 7993 / 7993 `$equiv` cells proven, all 5 outputs compared, 97 s |
| Without the WR_CFG 11 constraint | FAIL: 45 unproven (the paired ALLOW registers) |
| Without the CTRL[10:8] constraint | FAIL: 480 unproven (raw pin ownership and values of all engines) |

The two negative runs show the constraints are needed and the paired ALLOW invariant does real
work.

Proof method and limits, stated explicitly:
- Unbounded. `equiv_simple -seq 4` proved 7948 cells; `equiv_induct -seq 4` proved the other 45
  ("Proof for induction step holds. Entire workset of 45 cells proven!", step 1); final
  `equiv_status -assert`: 7993 proven, 0 unproven. Log summary:
  `verif/formal/compat/logs/equiv_compat_summary.txt`; full log:
  `verif/formal/compat/logs/equiv_compat_seq4.log.gz` (91.8 s).
- Base case (C5, accepted with this scope): the proof establishes equivalence for
  corresponding initial storage states. Registers with a reset start equal after reset.
  Storage without a reset (IMEM, FIFO memories) is matched by name, so it is assumed to hold
  the same initial contents in both cores. The proof says nothing about runs in which that
  storage starts with arbitrary, independent values in the two designs.

Command: `verif/formal/compat/equiv_compat.sh 4` (from `verif/formal/run_formal.sh`, step
`compat_equiv`). Yosys commands (gold and gate built separately, then compared):

```
read_verilog -DSYNTHESIS <core files> equiv_compat.v; hierarchy -top compat_<gold|gate>
prep -top compat_<gold|gate> -flatten; memory; opt_clean
equiv_make -blacklist blacklist.txt gold gate eq; hierarchy -top eq
equiv_simple -seq 4; equiv_induct -seq 4; equiv_status -assert
```

### Bounded cross-check (BMC miter)

`verif/formal/compat/fv_compat.v` with `run_compat.sh`: the same constraints as assumptions and
the same comparisons as assertions, BMC from reset. The RTL is read without `-formal`, so no
embedded harness assumption enters.

- PASS to 4 cycles (59 s). Depth 5 and more did not finish in the sandbox: Z3 ran more than
  30 min on step 5. This run is bounded and is not used as the compatibility proof.
- With `-DCOMPAT_LITERAL` (constraints on the 8-bit frame address, see C1) it FAILs at 6
  cycles, on the `uio_out` comparison. A counterexample dumped from an earlier variant of the
  harness (which still compared RD_STATUS on 16 bits) shows the mechanism. WR_CFG to engine 1
  with address 0x9B, which decodes as register 11, writes ALLOW = 0x0180. The following EXEC
  `set pins` drive is denied, so PIN_DENIED sets status bit 12 in Step 3a only.

## 2. Host-bus properties

`verif/formal/fv_host_spi_props.vh` (proof `host_spi`) and `fv_core_props.vh` (proof `core`).

| Property | Status | Assertion |
|---|---|---|
| F_HV_PULSE | frozen | `if ($past(h_valid)) assert (!h_valid);` (existing P3) |
| F_HOST_ONE | frozen; met by construction (C4: no additional assertion required) | One host transaction per clock: the bus is a single scalar `h_valid` with a single `h_cmd/h_eng/h_addr/h_data`. That the core has no second source is the structural check A1 (section 3). |
| F_H_STABLE | PROPOSED, not frozen (C3). Not recovered frozen-spec wording. | `if (!h_valid) assert ({h_cmd,h_eng,h_addr,h_data} == $past({h_cmd,h_eng,h_addr,h_data}));` Fields: all 32 command bits `h_cmd[3:0]`, `h_eng[3:0]`, `h_addr[7:0]`, `h_data[15:0]`. Not covered: `h_valid` itself (F_HV_PULSE), `spi_abort`. Reset: checked only in cycles where the current and the previous cycle are out of reset (`rst_n && $past(rst_n)`, after the initial cycle); in reset the fields are cleared to 0 and the property does not apply. |
| F_FRAME_ONE | PROPOSED, additional | at most one command per CS-low frame: `if (h_valid) assert (!s_seen);`, `s_seen` set by a command, cleared at CS fall. Inductive helper `assert (s_seen == (s_n == 32 && !h_valid));` |
| F_HOST_EXCL | frozen intent | per engine, in the `core` proof: the CTRL strobes (restart, release) never coincide with WR_TXF, WR_CFG, WR_IMEM, RD_RXF, EXEC or STEP to the same engine, and a CTRL strobe implies a CTRL command (so restart never coincides with a host TX FIFO push). The engine proof does not assume this exclusivity. |

Results: `host_spi` BMC 6 + k-induction 6 PASS (1 s). `core` proves with F_HOST_EXCL included
(see the `run_formal.sh` log).

Injected bugs:
- `h_addr` written at CS fall: caught by F_H_STABLE in BMC from reset.
- A second `h_valid` per frame: caught when induction fails (P1).
- `e_restart` also raised by WR_TXF: caught by F_HOST_EXCL in BMC.

## 3. Structural host-bus check

`verif/formal/structural/host_bus_check.py [routed.nl.v]` (also run by `run_formal.sh`,
without the routed netlist). This is a connectivity check on the netlists, not a formal
assumption.

| Check | What it shows | Result |
|---|---|---|
| A1 | Elaborated RTL, top module: all 34 host-bus bits of `u_core` (`h_valid`, `h_cmd`, `h_eng`, `h_addr`, `h_data`, `h_abort`) have exactly one driver, the matching `u_spi` output port; no other driver or bypass | PASS |
| A2 | Elaborated `pe_host_spi`: every one of those output bits is the Q of a flip-flop cell (`$sdff` / `$sdffe`), with no logic between register and port | PASS |
| B1 | Generic-gate synthesis of the whole top, flattened: from each SPI pin `ui_in[0..2]` all combinational paths end only at the D input of its synchronizer flop (`u_spi.sck_s[0]`, `cs_s[0]`, `mosi_s[0]`); no output reached | PASS |
| B2 | Same on the routed Step 3a netlist (run 48817588543, sg13cmos5l cells) | PASS |

Injected bugs:
- `u_core.h_valid` ORed with raw `ui_in[0]` in `project.v`: A1 and B1 FAIL.
- `h_valid` made combinational after its register in `pe_host_spi`: A2 FAIL.

## Clarifications (resolved Dec 12)

| | Resolution |
|---|---|
| C1 | ACCEPTED: the WR_CFG / RD_DBG restrictions apply to the decoded address `h_addr[3:0]`, aliases included. |
| C2 | ACCEPTED: RD_STATUS compared on bits 11:0; bit 12 (ERR_ANY) is outside the Step 1 contract. |
| C3 | F_H_STABLE stays PROPOSED, not frozen. |
| C4 | No additional F_HOST_ONE assertion; F_HOST_EXCL stays a separate property. |
| C5 | ACCEPTED with scope: equivalence for corresponding initial storage states (section 1). |

Original questions:

- **C1:** "WR_CFG address != 11" and "RD_DBG address <= 6" are applied to the decoded register
  address `h_addr[3:0]`, which both cores use. Read literally on the 8-bit frame address, an
  aliased address such as 0x9B still writes ALLOW in Step 3a, and the miter fails (section 1). Please confirm the decoded reading.
- **C2:** RD_STATUS read data is compared on bits 11:0, consistent with the `status[11:0]`
  contract. Bit 12 is ERR_ANY, which in Step 3a includes CONFLICT_ANY. A default-ALLOW conflict
  between two engines therefore sets it in Step 3a and not in Step 1.
- **C3:** the frozen F_H_STABLE assertion text was not recovered. The proposed form is above.
- **C4:** F_HOST_ONE is taken as met by construction plus A1. Is an additional formal assertion
  expected?
- **C5:** the equivalence base case assumes equal contents of non-reset storage (IMEM, FIFO
  memories) in both cores. Please confirm this is the intended meaning of compatibility.
