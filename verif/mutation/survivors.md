# Surviving mutants

Result of `python3 verif/mutation/mutate.py -j 2` (196 mutants, fixed sampling seed 2026):

| File | Mutants | Killed | Survived | Invalid |
|---|---|---|---|---|
| pe_engine.v | 150 | 139 | 11 | 0 |
| pe_core.v | 25 | 21 | 2 | 2 |
| pe_host_spi.v | 21 | 20 | 1 | 0 |
| **total** | 196 | 180 | 14 | 2 |

Kill rate over the 194 valid mutants: **92.8 %**. Of the 180 killed, 171 failed stage 1
(the first 80 mutants ran the whole lockstep suite, the rest a fast subset of it), 4 more failed the whole lockstep suite with 40 random seeds, and 5 (all in the
host port) passed every simulation and were caught only by the formal proofs. One of
those 5 (`bitcnt` reset value) changes no pin, since every frame clears the counter first; it
is caught by an internal invariant of the proof. `pe_host_spi.v`
has 21 mutation sites in total, so all of them were used. The 2 invalid mutants change the
`generate` loop that creates the engines and do not elaborate.

Every survivor was checked by hand. None changes anything visible outside the module:

| Mutant | Change | Why no test can see it |
|---|---|---|
| pe_core.v:100 | pin loop `p < 20` to `p <= 20` | iteration 20 writes bit 20 of a 20-bit vector: ignored |
| pe_core.v:174 | `_unused` lint wire | not connected to anything (lint only) |
| pe_engine.v:155 | config write `addr < 11` to `< 12` | register 11 does not exist; the write is dropped either way |
| pe_engine.v:179 | PUSH_THRESH clamp `> 16` to `>= 16` | 16 maps to 16 either way |
| pe_engine.v:184 | CRC_WIDTH clamp `> 16` to `>= 16` | same |
| pe_engine.v:310 | bit count clamp `> 16` to `>= 16` | same |
| pe_engine.v:293 | default `ed_valid = 1` | with the default count 0 the drive mask is 0: no pin changes |
| pe_engine.v:298 | default `lc_b = 1` | always assigned before it is read |
| pe_engine.v:299 | default `lc_l = 1` | always assigned before it is read |
| pe_engine.v:398, 466 | run counter saturates at 14 instead of 15 | the counter only matters when stuffing is on, where it never passes STUFF_N <= 15 (proved formally, docs/verification.md §5) |
| pe_engine.v:622 | reset `pend_nb = 1` | only read when `pend_v` is set, which resets to 0 |
| pe_engine.v:625 | reset RX read pointer 1 instead of 0 | a circular FIFO: the start slot does not matter; order is proved formally |
| pe_host_spi.v:52 | reset `h_valid = 1` | one command 0 (NOP) when reset is released: a no-op |
