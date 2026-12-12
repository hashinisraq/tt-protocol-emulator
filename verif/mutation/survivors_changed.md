# Mutation testing of the Step 1 + Step 3a logic (changed-lines scope)

`python3 verif/mutation/mutate.py --changed baseline-step0 -j 2` on `da51205` RTL: every
mutation site (same operators as the baseline run) on lines of `pe_core.v` and
`pe_engine.v` added or changed since `baseline-step0`. Stage 1: lockstep subset (random,
flags/debug, all global-register and pin-ownership tests), N = 3. Stage 2: survivors on the
whole lockstep suite with 40 random seeds. Stage 3: survivors against the formal proof of
their module. Mutants that need an illegal-in-lockstep host action were also run on the
full-chip SPI test.

| File | Mutants | Killed | Survived | Invalid |
|---|---|---|---|---|
| pe_core.v | 145 | 135 | 9 | 1 (does not compile) |
| pe_engine.v | 15 | 12 | 3 | 0 |
| **total** | 160 | 147 (incl. 1 hang, 2 by the SPI test) | 12 | 1 |

Scores (both reported, threshold unchanged):

- raw: 147 killed / 159 valid = **92.45 %** (target 92.8 %);
- standard mutation score, proven-equivalent mutants excluded: 147 / 147 = **100 %**.

### Equivalence proofs of the 12 survivors

Method: `verif/mutation/equiv_all.py` (driver) and `verif/mutation/equiv.sh` (one proof).
Both designs, original and mutant, are flattened at the `pe_core` boundary for the given N.
That boundary has 9 ports, which are every observable output of the chip core: `uo_pins`,
`uio_out`, `uio_oe`, `h_rdata`, `h_status`, `err`, `flags`, `pin_conflict`, `dbg_flat`. The
top level (`project.v`) adds only the SPI port in front of `h_*`, which is not mutated.
Yosys `equiv_make` pairs every same-named net (ports, all registers, internal nets) with an
`$equiv` cell; `equiv_simple -seq 4` and `equiv_induct -seq 4` must prove all of them;
`equiv_status -assert` fails otherwise. Each log records that all 9 ports are compared by
an `$equiv` cell. Tools: Yosys 0.71 (YoWASP build), Z3 5.5.0. Logs:
`verif/mutation/equiv_logs/<mutant>_N<n>.log`. Command (from `verif/mutation`):
`CHP='-chparam N <n>' [BL=<blacklist>] bash equiv.sh pe_core <gold dir> <mutant dir> pe_core.v pe_engine.v`,
or all at once: `python3 equiv_all.py`.

| Mutant | Change | N = 3 (silicon) | N = 4 | Notes |
|---|---|---|---|---|
| pe_core.v:62:20 | `NE = (N < 3) ? N : 3` → `(N <= 3)` | equivalent (8,126 / 8,126) | equivalent (10,557) | same value for N = 3 and N = 4 |
| pe_core.v:83:11 | release generate `g < 3` → `g <= 3` | equivalent | **not equivalent** (1 unproven: engine 3 `pin_release`) | at N = 4 it maps CTRL[11] to engine 3; killed by lockstep `test_release_only_engines_0_to_2` at N = 4 |
| pe_core.v:86:30 | `e_release = 0` → `1` (branch `g >= 3`) | equivalent | **not equivalent** (161 unproven) | branch exists only for N = 4; killed by the same N = 4 test |
| pe_core.v:132:17 | effective-ownership generate `g < N` → `<= N` | equivalent | equivalent | |
| pe_core.v:172:30 | `glb_rd` decode `&&` → `\|\|` | equivalent | equivalent | `glb_rd` only feeds the lint wire |
| pe_core.v:172:39 | `glb_rd` decode `==` → `!=` | equivalent | equivalent | same |
| pe_core.v:207:19 | BAD_CMD loop `x < N` → `<= N` | equivalent | equivalent | |
| pe_core.v:265:26 | level loop `l < N` → `<= N` | equivalent | equivalent | still bounded by `l < 4` |
| pe_core.v:317:19 | `_unused` lint wire | equivalent (8,125) | equivalent (10,556) | |
| pe_engine.v:305:31 | default `flag_idx = 0` → `1` | equivalent* (8,108) | equivalent* (10,533) | *blacklist, see below |
| pe_engine.v:305:48 | default `flag_val = 0` → `1` | equivalent* (8,120) | equivalent* (10,549) | *blacklist, see below |
| pe_engine.v:309:16 | default `will_push = 0` → `1` | equivalent (8,126) | equivalent (10,557) | |

Numbers in brackets: `$equiv` cells, all proven.

At N = 3 (the silicon build) all 12 are equivalent. At N = 4 (a simulation-only build), 10
are equivalent; 83:11 and 86:30 change behavior, and both are killed by the N = 4 lockstep test
added for this.

**The two blacklisted proofs (`pe_engine.v:305`).** The blacklist removes only the mutated
net from name matching: the engines' `flag_idx` (or `flag_val`) output and the core wire
carrying it, `e_flag_idx` (`e_flag_val`). The 9 ports and every register, `flags_q`
included, stay in the proof and are proven equal. The excluded net is unobservable at the
`pe_core` boundary:

- its only consumer is `pe_core.v:186`, `if (e_flag_we[f]) flags_d[e_flag_idx[...]] = e_flag_val[f]`;
- in `pe_engine.v`, every assignment of `flag_we = 1` (lines 372, 571, 572) assigns
  `flag_idx` and `flag_val` in the same branch, so the mutated default is only visible when
  `flag_we = 0`, when the consumer ignores it;
- the engine is instantiated only inside `pe_core`; `flag_idx` / `flag_val` are not chip ports.

These justifications are why the blacklisted net may be excluded. The blacklist alone is not
the evidence; the proven equality of all ports and registers is.

Why the raw rate is lower than the baseline's: the changed-lines scope takes every site on a
changed line, including generate-loop guards, lint wires and default assignments that a random
sample of the whole file dilutes.

### Why each survivor has no effect (informal reading; the proofs above are the evidence)

| Mutant | Change | Why it has no visible effect |
|---|---|---|
| pe_core.v:62 | `NE = (N < 3)` to `(N <= 3)` | gives 3 for N = 3 and for N = 4 |
| pe_core.v:83 | release generate `g < 3` to `g <= 3` | engine 3 does not exist at N = 3 (at N = 4 it would map CTRL[11]) |
| pe_core.v:86 | `e_release = 0` to `1` in the `g >= 3` branch | branch not elaborated at N = 3 |
| pe_core.v:132 | effective-ownership generate `g < N` to `<= N` | extra iteration writes bits beyond the bus: dropped |
| pe_core.v:172 (2) | `glb_rd` decode | `glb_rd` only feeds the lint `_unused` wire |
| pe_core.v:207 | BAD_CMD loop `x < N` to `<= N` | extra iteration reads `en[N]` (does not exist) |
| pe_core.v:265 | FIFO level loop `l < N` to `<= N` | still bounded by `l < 4`; engine 3's bits read 0; formal proof (levels bits 15:12 = 0) passes |
| pe_core.v:317 | `_unused` lint wire | not connected |
| pe_engine.v:305 (2) | defaults of `flag_idx` / `flag_val` | only used when `flag_we` is set, which always assigns them |
| pe_engine.v:309 | default `will_push = 1` | always assigned before use (on a changed line only because `drv_any` was added to it) |

Finding (closed): the mutants `pe_core.v:208` (BAD_CMD for EXEC/STEP to an enabled engine)
first survived lockstep and formal, because both assumed the host rule "EXEC/STEP only while
disabled"; only the full-chip SPI test killed them. Now killed by four independent checks:
model test `test_exec_step_while_enabled_executes_and_divider_runs`, lockstep tests
`test_exec_step_enabled_bad_cmd` and `test_random_exec_enabled`, and the formal proof
`core_exec_any` (run without the host rule). Closing this gap exposed a model/RTL
discrepancy in that illegal case (the model froze the clock divider for the cycle, the RTL
does not); the model was aligned to the RTL and docs/isa.md §9 now states the behavior.

