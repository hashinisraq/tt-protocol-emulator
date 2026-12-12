# Physical experiments against Step 3a

Reference (immutable, approved): Step 3a, commit da51205, GDS run 48817588543.
Each experiment is config-only, on its own branch, and is not merged to main.

| # | Branch / commit | Change | Run | Status |
|---|---|---|---|---|
| 1 | exp-grt-hold-0p10 / fef2883 | GRT_RESIZER_HOLD_SLACK_MARGIN 0.05 -> 0.10 | 48933327121 | INVALID (timing-resizer consumer disabled): consumer step disabled, netlist identical ([report](exp1_grt_hold_margin_INVALID.md)) |
| 2 | exp-post-grt-repair / dac5813 | RUN_POST_GRT_DESIGN_REPAIR true | 48933336276 | VALID, NOT ADOPTED (decided Dec 12): 0 buffers, 0 resizes, logic netlist identical; deltas are re-placement and re-route variation ([report](exp2_post_grt_design_repair.md)) |
| 3 | exp-post-grt-timing / deb9aa6 | RUN_POST_GRT_RESIZER_TIMING true, GRT hold margin 0.10 | 48950982875 | VALID, structural hold improvement, PREFERRED M5 CANDIDATE (decided Dec 12): 11 hold buffers, fast hold +0.065 -> +0.102 ns (achieved in this run, not a guaranteed 0.10 ns margin); trade-offs: setup -0.09 / -0.26 / -0.09 ns, max slew 512 -> 531, max fanout 57 -> 75 ([report](exp3_post_grt_resizer_timing.md)) |

Comparisons are made with `verif/ppa/routed_compare.py`.

## Decisions (Dec 12)

- Experiment 1: INVALID, excluded from optimisation conclusions, evidence kept.
- Experiment 2: VALID, no structural benefit, NOT ADOPTED.
- Experiment 3: VALID, structural hold improvement, PREFERRED CANDIDATE for the M5 final physical
  configuration. Not merged; the Step 3a reference and the main configuration are unchanged.

M5 actions for experiment 3:
1. Rerun this configuration on the fully integrated design (with IRQ and timestamp) and
   compare it with the default configuration on the same design.
2. Confirm that the higher max slew and max fanout counts introduce no new sign-off problems
   there.
3. Report the achieved fast-corner hold slack as measured. The 0.10 ns margin setting does
   not guarantee a 0.10 ns final hold slack.
