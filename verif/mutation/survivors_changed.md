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

Kill rate (valid mutants): 147 / 159 = **92.5 %**, 0.3 points below the 92.8 % target.

Every one of the 12 survivors is **proven equivalent** to the original RTL by a sequential
equivalence check of the flattened `pe_core` (N = 3, as on silicon):
`verif/mutation/equiv.sh` (Yosys `equiv_make` / `equiv_simple -seq 4` / `equiv_induct -seq 4`,
`equiv_status -assert`). For 10 of them the whole design, outputs and every internal net, is
proven equal. For the two `pe_engine.v:305` defaults, only the mutated engine output and the
core wire carrying it (`flag_idx` / `flag_val`, used only when `flag_we` is set) are excluded
from matching; everything else, all outputs included, is proven equal. No test can kill an
equivalent mutant, so the 12 are not verification gaps. Over the non-equivalent mutants the
score is 147 / 147.

Why the raw rate is lower than the baseline's: the changed-lines scope takes every site on a
changed line, including generate-loop guards, lint wires and default assignments that a random
sample of the whole file dilutes.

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

Possible follow-up (not needed for silicon): an N = 4 lockstep random run with CTRL[11]
would kill pe_core.v:83 and :86.
