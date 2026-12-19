# RTL measurements and synthesis

The benchmark uses 1280 × 720 mono8 input, a 640 × 360 intermediate and 640 × 360 output. The split sampler is the default. The 100 MHz column converts counts using a target clock. The assessment below records the status of the routed clock separately from simulated cycle counts.

<!-- Begin Part C assessment -->
## Part C goal versus result

**Split synthesis.** [Text](split/area.txt) and [JSON](split/stat.json) agree on **1,255 LUTs** (1,231 logic + 24 distributed RAM), **1,113 flip-flops**, 9 DSP48E1s and 119 RAMB18 equivalents. [Cell counts and Vivado results](part-c.md)

The limits below apply to the default split RTL. The [README](../README.md#ip-performance-and-resource-budgets) explains the allocations.

| Criterion | Goal | Measured or derived result | Status |
|---|---:|---|---|
| Full-frame clean latency (cycles) | ≤ 1,250,000 | **1,170,933** [RTL CSV](split/rtl.csv), +79,067 headroom | Met (RTL simulation) |
| Full-frame gaps latency (cycles) | ≤ 2,000,000 | **1,306,026** [RTL CSV](split/rtl.csv), +693,974 headroom | Met (RTL simulation) |
| Full-frame stress latency (cycles) | ≤ 2,000,000 | **1,764,360** [RTL CSV](split/rtl.csv), +235,640 headroom | Met (RTL simulation) |
| Repeated clean start-to-start period (cycles) | ≤ 1,250,000 | **1,170,949** [RTL CSV](split/rtl.csv), +79,051 headroom | Met (RTL simulation) |
| LUTs (logic + memory) | ≤ 2,660 | **1,255** [Text](split/area.txt) and [JSON](split/stat.json), +1,405 headroom | Met (synthesis) |
| Registers | ≤ 2,660 | **1,113** [Text](split/area.txt) and [JSON](split/stat.json), +1,547 headroom | Met (synthesis) |
| DSP48E1 | ≤ 12 | **9** [Text](split/area.txt) and [JSON](split/stat.json), +3 headroom | Met (synthesis) |
| RAMB18 equivalents | ≤ 128 | **119** [Text](split/area.txt) and [JSON](split/stat.json), +9 headroom | Met (synthesis) |
| Clock with registered I/O | 100 MHz / 10.000 ns | 100.00 MHz, WNS +0.779 ns, WHS +0.049 ns, TNS 0.000 ns, THS 0.000 ns, WPWS +3.750 ns. [Timing](registered/rtl_timing.rpt) | Met in fixture |
| Registered routing and constraints | Complete, zero flags | Fully routed, no routing errors, 0 constraint flags. [Route](registered/rtl_route.rpt) and [checks](registered/rtl_constraints.rpt) | Met |
| IP + fixture LUTs (logic + memory) | ≤ 2,660 | **1,452** [Vivado](registered/rtl_utilization.rpt), +1,208 headroom | Met (including fixture) |
| IP + fixture Registers | ≤ 2,660 | **1,479** [Vivado](registered/rtl_utilization.rpt), +1,181 headroom | Met (including fixture) |
| IP + fixture DSP48E1 | ≤ 12 | **4** [Vivado](registered/rtl_utilization.rpt), +8 headroom | Met (including fixture) |
| IP + fixture RAMB18 equivalents | ≤ 128 | **119** [Vivado](registered/rtl_utilization.rpt), +9 headroom | Met (including fixture) |
| Kernel projection at registered clock | ≥ 30 frames/s | 85.40 frames/s clean, 56.68 frames/s from stressed single-job latency. [Cycles](split/rtl.csv) | Meets modeled goal |
| Standalone IP clock on `xc7z020clg484-1` | 100 MHz / 10.000 ns | 100.00 MHz constraint, WNS +0.558 ns, WHS +0.036 ns, TNS 0.000 ns, THS 0.000 ns, WPWS +3.750 ns. [Timing](vivado/rtl_timing.rpt) | Routing failed |
| Standalone routing and constraints | Complete, zero flags | 181 nets flagged as antennas/islands, 0 constraint flags. [Route](vivado/rtl_route.rpt) and [checks](vivado/rtl_constraints.rpt) | Check failed |
| Standalone IP LUTs (logic + memory) | ≤ 2,660 | **1,351** [Vivado](vivado/rtl_utilization.rpt), +1,309 headroom | Met (utilization only) |
| Standalone IP Registers | ≤ 2,660 | **1,206** [Vivado](vivado/rtl_utilization.rpt), +1,454 headroom | Met (utilization only) |
| Standalone IP DSP48E1 | ≤ 12 | **4** [Vivado](vivado/rtl_utilization.rpt), +8 headroom | Met (utilization only) |
| Standalone IP RAMB18 equivalents | ≤ 128 | **119** [Vivado](vivado/rtl_utilization.rpt), +9 headroom | Met (utilization only) |
| Standalone kernel projection | ≥ 30 frames/s | 85.40 frames/s repeated clean and 56.68 frames/s inferred from stress latency at 100 MHz | Conditional |

The [timing fixture](../flow/camera_timing_shell.sv) puts synchronous launch and capture registers around the complete IP. Its total utilization includes these registers and their feedback logic. Comparing the total with the IP budget checks whether even this larger build fits. The fixture tests timing only. Frame rates combine the routed clock, when verified, with separate RTL bus simulations. No live DDR or camera rate was measured.

**Standalone limitation.** Vivado flagged the out-of-context routing. Timing margins from that run are diagnostic. The registered build cannot certify the standalone [I/O assumptions](../docs/decisions.md#timing-revision). Inspect the affected nets in the integrated design and rerun routing and timing checks with the actual clock tree before deployment.

**Standalone IP hold slack** by [path group](vivado/rtl_paths.tsv) was input +3.404 ns, internal +0.036 ns, output +0.616 ns. [Run details](vivado/rtl_run.tsv) include the slacks before post-route optimization.

**Registered fixture hold slack** by [path group](registered/rtl_paths.tsv) was input +4.901 ns, internal +0.049 ns, output +0.053 ns. [Run details](registered/rtl_run.tsv) include the slacks before post-route optimization.

The largest reported stress job uses 1,764,360 cycles. Together with the repeated clean period, these measurements require at least **52.931 MHz** for 30 frames/s in the tested bus profiles. Frame rates exclude ROS 2, driver overhead beyond the test harness and physical DDR service. The stress throughput uses one-frame latency.
<!-- End Part C assessment -->

## Verification

- [Python and host](unit.txt) passed 10 tests. [Native C++](native.txt) passed 46 cases with both standalone passes and the integrated kernel.
- [Pixel bank](bank.txt) completed 115,240 synchronous reads and 86,400 retention checks with zero mismatches across all 57,600 addresses.
- [Axis tests](axes.txt) checked every table entry for 38,320 horizontal and 194,220 vertical dimension pairs against exact division.
- [Split RTL](split/rtl.csv) passed 55 jobs, comparing 2,364,188 intermediate and 1,926,968 output bytes with zero mismatches. That covers 261,291 read bursts and 67,091 write bursts. Two jobs intentionally inject response errors and check that the error flag is set.
- [Compact RTL](compact/rtl.csv) passed the same 55 jobs. Both configurations check every transferred byte, burst address, response barrier and output count. The matching [split log](split/rtl.txt) and [compact log](compact/rtl.txt) record completion.
- Both plots below decode captured RTL writes. Against the synthetic, undistorted grid the mean absolute pixel error falls from 70.78 to 7.60 gray levels (89.3% reduction). This evaluates one known distortion model. The bit-exact verification above compares hardware with the quantized algorithm, a different question.

| Resized DDR image | Rectified DDR image |
|---|---|
| ![Resized test image](resized.png) | ![Corrected test image](rectified.png) |

## Latency and overlap

| Memory | Setup | Resize | Rectify | Total cycles | FIFO full cycles | ms at 100 MHz | fps at 100 MHz | MHz for 30 fps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| clean | 4,481 | 921,626 | 244,826 | 1,170,933 | 0 | 11.709 | 85.40 | 35.128 |
| gaps | 4,481 | 942,251 | 359,294 | 1,306,026 | 0 | 13.060 | 76.57 | 39.181 |
| stress | 4,481 | 1,109,189 | 650,690 | 1,764,360 | 424 | 17.644 | 56.68 | 52.931 |

The time budget is 33.333 ms. The two consecutive start intervals in the clean run were 1,170,949 and 1,170,949 clocks, including the test driver's counter reads and restart. This corresponds to 85.40 frames/s at 100 MHz. The sweep uses reciprocal job latency. Real host overhead and DDR service can move either figure.

Read and write beats completed on the same edge in 14,396 resize cycles and 53,985 rectification cycles. The map path accepted 16 consecutive words at its peak. The first map request was accepted at cycle 926,108, after the last intermediate response at 926,107. The last output response and kernel completion both occurred at cycle 1,170,933.

## Xilinx 7-series mapping

| Sampler | LUT incl. RAM | Flip-flops | DSP48E1 | 18 Kb RAM equivalents | Clean cycles |
|---|---:|---:|---:|---:|---:|
| [split](split/area.txt) | 1,255 | 1,113 | 9 | 119 | 1,170,933 |
| [compact](compact/area.txt) | 1,281 | 1,096 | 9 | 119 | 1,170,929 |

The totals count primitives after synthesis without pads, including the preserved memory submodules. Total LUTs include four LUTs per RAM32M. Both [split](split/check.txt) and [compact](compact/check.txt) structural checks passed. The [split path](split/path.txt) and [compact path](compact/path.txt) are partial timing diagnostics with missing arcs. Neither establishes timing closure. The Part C table uses Vivado implementation evidence when available.

[Tool versions](tools.txt) and the [test protocol](../plans/testbench.md) identify how to regenerate these measurements.
