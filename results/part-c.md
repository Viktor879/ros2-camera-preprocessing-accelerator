# Part C · Clock, throughput and resource evidence

[Full goal comparison](summary.md#part-c-goal-versus-result) · [Budget rationale](../README.md#ip-performance-and-resource-budgets) · [RTL measurements](split/rtl.csv)

## Clock and throughput

The split accelerator targets 30 frames/s at 100 MHz (10 ns). The Yosys path excerpts lack timing arcs. Only Vivado results appear below.

| Vivado build | Constraint | Setup WNS | Hold WHS | Routing | 10 ns goal |
|---|---:|---:|---:|---|---|
| [Registered I/O](registered/rtl_timing.rpt) | 10.000 ns | +0.779 ns | +0.049 ns | [Fully routed, zero errors](registered/rtl_route.rpt) | Met |
| [Standalone IP](vivado/rtl_timing.rpt) | 10.000 ns | +0.558 ns | +0.036 ns | [181 nets flagged as antennas/islands](vivado/rtl_route.rpt) | Unverified |

The [registered fixture](../flow/camera_timing_shell.sv) places launch and capture registers around the IP. At its verified 100 MHz, the simulated clean start interval of 1,170,949 cycles projects to **85.40 frames/s**. One stressed job takes 1,764,360 cycles (17.644 ms, **56.68 frames/s** by reciprocal latency). The slower projection meets the 30 frames/s target. DDR service, ROS 2 and camera throughput on hardware remain unmeasured.

**Standalone routing failed.** Positive timing margins are diagnostic until the IP routes cleanly. The registered build establishes timing only in its own launch and capture environment.

## Resource budgets

| Source | LUT incl. RAM | FF | DSP48E1 | RAMB18 equiv. | Budget check |
|---|---:|---:|---:|---:|---|
| IP limit | 2,660 | 2,660 | 12 | 128 | — |
| [Yosys split · area.txt](split/area.txt) | 1,255 | 1,113 | 9 | 119 | Within |
| [Yosys split · stat.json](split/stat.json) | 1,255 | 1,113 | 9 | 119 | Within |
| [Yosys compact · area.txt](compact/area.txt) | 1,281 | 1,096 | 9 | 119 | Within |
| [Yosys compact · stat.json](compact/stat.json) | 1,281 | 1,096 | 9 | 119 | Within |
| [Vivado IP + fixture](registered/rtl_utilization.rpt) | 1,452 | 1,479 | 4 | 119 | Within |
| [Vivado IP only](vivado/rtl_utilization.rpt) | 1,351 | 1,206 | 4 | 119 | Within |

Vivado and Yosys map the RTL independently. The Vivado fixture total includes the surrounding registers and feedback logic. The budget check only compares resource use.

## Reproducing the synthesis counts

For each variant, [synth.ys](../flow/synth.ys) writes both reports from the same mapped design in consecutive commands. [synth.sh](../flow/synth.sh) selects the sampler. Compare `=== design hierarchy ===` in the text with `design.num_cells_by_type` in JSON. Both include the memory submodules. Count each block once.

| Primitive | Split text | Split JSON | Compact text | Compact JSON |
|---|---:|---:|---:|---:|
| `DSP48E1` | 9 | 9 | 9 | 9 |
| `FDRE` | 1,008 | 1,008 | 991 | 991 |
| `FDRE_1` | 100 | 100 | 100 | 100 |
| `FDSE` | 5 | 5 | 5 | 5 |
| `LUT2` | 289 | 289 | 302 | 302 |
| `LUT3` | 195 | 195 | 201 | 201 |
| `LUT4` | 155 | 155 | 154 | 154 |
| `LUT5` | 354 | 354 | 349 | 349 |
| `LUT6` | 238 | 238 | 251 | 251 |
| `RAM32M` | 6 | 6 | 6 | 6 |
| `RAMB18E1` | 7 | 7 | 7 | 7 |
| `RAMB36E1` | 56 | 56 | 56 | 56 |

**Split** · LUT1–6 plus RAM32M = 0 + 289 + 195 + 155 + 354 + 238 + 4 × 6 = **1,255 LUTs**. 1,008 FDRE + 100 FDRE_1 + 5 FDSE = **1,113 FFs**. 7 + 2 × 56 = **119 RAMB18 equivalents**.

**Compact** · LUT1–6 plus RAM32M = 0 + 302 + 201 + 154 + 349 + 251 + 4 × 6 = **1,281 LUTs**. 991 FDRE + 100 FDRE_1 + 5 FDSE = **1,096 FFs**. 7 + 2 × 56 = **119 RAMB18 equivalents**.

## Reproduction and file identity

Run `make synth synth-compact` to regenerate both pairs under `build/` and `build/compact/`. Run `make evidence` for a full rebuild of the simulation and Yosys results. Run `make verify` to check the saved results. The [report generator](../flow/report.py) strips trailing whitespace before saving outputs. [Tools](tools.txt) · [Individual file hashes](checksums.sha256)

RTL and synthesis inputs, SHA-256 of the ordered checksum lines · `a1cebd45d458c148f13a728803891e4d2ae64e9f81f5a7311cd23aedf560c2ed`

- [split/area.txt](split/area.txt) · `42472046d2122eafbff4caab183d1a18f59b474353f7db42d51caae940449977`
- [split/stat.json](split/stat.json) · `01ffb35588ed6aad8b64ddc07bb671aeecac848092b2a23317849f51944ead2f`
- [compact/area.txt](compact/area.txt) · `ee33df560698c8e2b6b2f8bad4c0a2211c78e96ecd0c42095d821526649e3254`
- [compact/stat.json](compact/stat.json) · `47c86ef6299be6819240094eb6c60a6ff006b7241a6c14f2026d87745e9c6069`
