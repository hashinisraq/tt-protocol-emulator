# Physical experiments against Step 3a

Reference (immutable, approved): Step 3a, commit da51205, GDS run 48817588543.
Each experiment is config-only, on its own branch, and is not merged to main.

| # | Branch / commit | Change | Run | Status |
|---|---|---|---|---|
| 1 | exp-grt-hold-0p10 / fef2883 | GRT_RESIZER_HOLD_SLACK_MARGIN 0.05 -> 0.10 | 48933327121 | INVALID: consumer step disabled, netlist identical ([report](exp1_grt_hold_margin_INVALID.md)) |
| 2 | exp-post-grt-repair / dac5813 | RUN_POST_GRT_DESIGN_REPAIR true | 48933336276 | VALID, NOT ADOPTED (decided Dec 12): 0 buffers, 0 resizes, logic netlist identical; deltas are re-placement and re-route variation ([report](exp2_post_grt_design_repair.md)) |
| 3 | exp-post-grt-timing / deb9aa6 | RUN_POST_GRT_RESIZER_TIMING true, GRT hold margin 0.10 | 48950982875 | VALID: step ran with -hold_margin 0.1, 11 hold buffers, fast hold +0.065 -> +0.102 ns; setup -0.09..-0.26 ns, fanout violations 57 -> 75. Adoption decision pending ([report](exp3_post_grt_resizer_timing.md)) |

Comparisons are made with `verif/ppa/routed_compare.py`.
