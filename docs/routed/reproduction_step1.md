# Toolchain reproduction of the Step 1 routed result

Unchanged RTL (`985d192`: `src/`, `info.yaml`, `test/` identical to `d176db7`) on the pinned
toolchain (tt-gds-action `715292c32fb10dbb8efe8e4378e66828e6977c05`, tt-support-tools
`86656d938f82c9a21c704294be885e0d21d8b136`, LibreLane 3.1.0rc1, Yosys 0.71, PDK `e73adb40`),
CI run 48802796329, compared with the approved Step 1 run 48365034930.

| Compared | Result |
|---|---|
| `metrics.json` (239 fields) | 229 identical; the 10 that differ are runtimes only (`dpl__legalize__runtime`, 9 `global_route__fastroute__*_s`) |
| `resolved.json` (full flow configuration) | identical |
| Routed netlist `final/nl/*.nl.v` | byte-identical |
| Post-route STA, all 3 corners: `max.rpt`, `min.rpt`, `checks.rpt`, `power.rpt`, `wns/ws/tns` | byte-identical |
| GDS job log, 780 numeric result lines (placement, CTS, resizer, routing, antenna, checker, Fmax) | identical (2 lines differ only by a temporary file name) |
| gds / precheck / gl_test | pass / pass / pass |

Third data point: run 48802836259 (tag `step1-approved`, unpinned: moved tag `e87a6d0`,
tt-support-tools `a329b99`) gives the same 780 log result lines.

Conclusion: the flow is deterministic for this design on this toolchain. Routed differences
between steps are caused by the design change, not by run-to-run noise. A small netlist
change can still move placement a lot (Step 1 vs baseline: slow setup +2.49 ns with more
logic), so a step's routed delta includes that placement sensitivity.
