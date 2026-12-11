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
| pe_core.v | 145 | 137 | 8 | 1 (generate loop bound, does not elaborate) |
| pe_engine.v | 15 | 12 | 3 | 0 |
| **total** | 160 | 147 (incl. 1 hang, 2 by the SPI test) | 12 | 1 |

Kill rate (valid mutants): 147 / 159 = **92.5 %**, below the 92.8 % target by 0.3 points.
All 12 survivors were checked by hand and none changes behavior of the silicon build
(N = 3); excluding them, every behavior-changing mutant was killed. The changed-lines scope
contains more structural code (generate loops, defaults, lint wires) than the random sample
of the baseline run, so the two percentages are not directly comparable.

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

Finding: the mutants `pe_core.v:208` (BAD_CMD for EXEC/STEP to an enabled engine) survive
lockstep and formal because both assume the host rule "EXEC/STEP only while disabled"; the
full-chip test `test_global_regs_via_spi` kills both. Gap G2/G3 follow-up: a core-level
property for this BAD_CMD case needs a harness without that assumption.

Possible follow-up (not needed for silicon): an N = 4 lockstep random run with CTRL[11]
would kill pe_core.v:83 and :86.
