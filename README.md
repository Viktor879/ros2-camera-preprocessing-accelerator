# ROS 2 camera preprocessing accelerator

**Chaoyuan Pan and Manish Nadella** · NYU Tandon · Advanced Hardware Design

A two-pass FPGA block downsamples a 1280 × 720 monochrome frame, then corrects lens distortion at 640 × 360. The target is 30 frames/s. A host supplies the frame and a reusable calibration map. The accelerator writes both the intermediate and the corrected image, so a mismatch can be traced to one pass.

[**Part C evidence**](results/part-c.md) · [Goal comparison](results/summary.md#part-c-goal-versus-result)

Raw reports at revision [`3587d13740`](https://github.com/Viktor879/ros2-camera-preprocessing-accelerator/tree/3587d13740640c0522ccf2687ffb7ea4b3c518f0/results) · [Yosys text](https://github.com/Viktor879/ros2-camera-preprocessing-accelerator/blob/3587d13740640c0522ccf2687ffb7ea4b3c518f0/results/split/area.txt) · [Yosys JSON](https://github.com/Viktor879/ros2-camera-preprocessing-accelerator/blob/3587d13740640c0522ccf2687ffb7ea4b3c518f0/results/split/stat.json) · [Registered timing](https://github.com/Viktor879/ros2-camera-preprocessing-accelerator/blob/3587d13740640c0522ccf2687ffb7ea4b3c518f0/results/registered/rtl_timing.rpt) · [Standalone routing](https://github.com/Viktor879/ros2-camera-preprocessing-accelerator/blob/3587d13740640c0522ccf2687ffb7ea4b3c518f0/results/vivado/rtl_route.rpt)

<!-- CAM1 measurements -->
## Implementation results

The default split design targets **30 frames/s** at **100 MHz** on the XC7Z020-1. Both variants passed 55 RTL jobs each. The default matched 2,364,188 intermediate bytes and 1,926,968 output bytes exactly.

**Split synthesis.** [Text](results/split/area.txt) and [JSON](results/split/stat.json) agree on **1,255 LUTs** (1,231 logic + 24 distributed RAM), **1,113 flip-flops**, 9 DSP48E1s and 119 RAMB18 equivalents. [Cell counts and Vivado results](results/part-c.md)

**Registered timing fixture.** Vivado fully routed the accelerator with on-chip input and output registers at **100 MHz**, with +0.779 ns setup slack and +0.049 ns hold slack. [Timing report](results/registered/rtl_timing.rpt) · [Route status](results/registered/rtl_route.rpt)

The [simulated clean start interval](results/split/rtl.csv) was 1,170,949 cycles, which projects to **85.40 frames/s** at that clock. Heavy stalls took 1,764,360 cycles, or 17.64 ms per job (**56.68 frames/s** by reciprocal latency). These are kernel projections. Physical DDR, ROS 2 and live camera throughput remain unmeasured.

**Standalone IP.** 181 nets flagged as antennas/islands. The timing report shows +0.558 ns setup and +0.036 ns hold. **Standalone timing remains unverified.** [Timing report](results/vivado/rtl_timing.rpt) · [Route status](results/vivado/rtl_route.rpt)

| Resource | IP budget | [Standalone](results/vivado/rtl_utilization.rpt) | [IP + fixture](results/registered/rtl_utilization.rpt) |
|---|---:|---:|---:|
| LUTs (logic + memory) | 2,660 | 1,351 | 1,452 |
| Registers | 2,660 | 1,206 | 1,479 |
| DSP48E1 | 12 | 4 | 4 |
| RAMB18 equivalents | 128 | 119 | 119 |

[Part C goal versus result](results/summary.md#part-c-goal-versus-result) · [Timing and memory changes](docs/decisions.md#timing-revision)
<!-- End CAM1 measurements -->

| Resized frame with simulated barrel distortion | Corrected frame from the RTL |
|---|---|
| ![Resized test target](results/resized.png) | ![Rectified test target](results/rectified.png) |

[Measured results](results/summary.md) · [Offline demo](results/CAM1_Demo.html) · [Interface and arithmetic](plans/modules.md) · [Verification](plans/testbench.md) · [Run instructions](docs/run.md) · [Class demo notes](docs/demo.md)

## Try it

Open `results/CAM1_Demo.html` locally in a browser. Both images come from captured RTL writes. Select a pixel to see the four source samples, or choose the heavy-stall run and lower the assumed clock to 50 MHz. That crosses the 30 fps threshold. The viewer works offline.

From the repository root on Linux with Python 3.12, GNU Make, Bash and a C++17 compiler, the following uses the tested Python packages for the hardware tools. Use a path without spaces.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements-tools.txt
make verify
make reproduce
```

`make verify` checks the saved sources and evidence using only Python's standard library. `make reproduce` regenerates vectors, runs the native baseline, host tests, isolated scheduler and both RTL variants, then synthesizes both and builds an evidence set in `build/evidence/`. The checked-in results stay unchanged. For a shorter start, `make quick` needs only NumPy and a C++ compiler. [Alternative local, NYU and vendor flows](docs/run.md) include Vitis HLS and Vivado Tcl scripts.

## What the hardware computes

1. **Resize.** For destination `(x,y)`, sample the input at `(x·Wi/Wr, y·Hi/Hr)`. Both axes use an origin-aligned lattice. A schedule RAM selects which incoming 2 × 2 windows produce output. At exactly 2:1 the result is the even rows and columns, so the tests also include fractional ratios.
2. **Rectify.** Map word `y·Wo+x` gives an inverse coordinate in the resized image. The low 16 bits hold horizontal position, the high 16 bits vertical position. Both are signed counts of 1/32 pixel. Coordinates clamp at the edge, then round down to that grid. Negative input fields clip to zero.
3. **Interpolate.** For integer fractions `a,b` in 0…31, compute `T=(32−a)p00+a·p10` and `B=(32−a)p01+a·p11`. Each pass emits `((32−b)T+bB+512) >> 10`. Retaining both horizontal results at 13 bits and the final numerator at 18 bits avoids an extra rounding step.

The [Python model](model/reference.py), [Vitis HLS source](src/hls/camera.cpp) and [SystemVerilog datapath](src/rtl/bilinear.sv) implement the same image convention. The RTL is the implementation used for the reported clock counts and area. The C++ baseline was tested natively. Vitis C/RTL co-simulation has a separate target and has not been run.

## System architecture

```mermaid
flowchart TD
    PS["ROS 2 host and four DDR buffers"] -->|"AXI4-Lite"| CTRL["Frame controller"]
    CTRL -->|"Pass 1"| INPUT["Input burst reader"]
    INPUT -->|"Serialized mono8"| WIN["Line RAM and resize window"]
    WIN -->|"Four samples and fractions"| BLEND["Shared bilinear pipeline"]
    BLEND -->|"Pass 1 bytes"| STORE["Intermediate writer"]
    BLEND -->|"Pass 1 copy"| BANK["Four parity banks"]
    STORE -->|"Final write response"| CTRL
    CTRL -->|"Pass 2 after scan and response"| MAP["Map burst reader"]
    MAP -->|"One coordinate pair"| BANK
    BANK -->|"Four parallel reads"| BLEND
    BLEND -->|"Pass 2 bytes"| OUT["Output writer"]
    OUT -->|"Final write response"| CTRL
```

The two reader roles share a [burst reader](src/rtl/read_dma.sv). Both writer roles share a [byte packer and 32-word FIFO](src/rtl/write_dma.sv). A [controller](src/rtl/camera_top.sv) sequences passes. Within each pass, reading the next burst, processing the current samples and retiring earlier writes overlap. The clean benchmark recorded concurrent read and write handshakes on 14,396 resize clocks and 53,985 rectification clocks.

**Why keep an entire intermediate image?** The first map entry can reference the last row. The [HLS baseline](src/hls/camera.cpp) handles that with four indexed intermediate loads per output. The [RTL](src/rtl/rectify_banks.sv) mirrors each resized byte into one of four banks by row and column parity. Each interior 2 × 2 window touches every bank exactly once, even for a random map. An arbitrary map therefore needs no external reads of the intermediate. Under identical clean bus service, identity, radial and shuffled maps took exactly the same number of clocks.

**What crosses the boundary?** The [AXI4-Lite registers](src/rtl/control_regs.sv) accept four 32-bit DDR addresses, three width/height pairs and one start bit. The AXI memory port issues 32-bit INCR bursts of up to 16 beats. Images are tightly packed mono8. Bases are 64-byte aligned. Widths are multiples of four. Input is at most 1280 × 720 and strictly larger in each axis than the intermediate. Intermediate and output are each at most 640 × 360. The host [driver](host/driver.py) strips row padding, checks buffers and preserves the input header for [ROS 2 publication](host/ros2_node.py). See the [register map, signal ordering and width bounds](plans/modules.md).

**AXI timing.** All 100 input bits, including reset, are sampled on the falling edge. The next rising edge transfers data and updates the core. This assumes a synchronous source that launches after the preceding rising edge and meets the documented 0.2 to 1.0 ns input window. See the [half-cycle constraints and memory changes](docs/decisions.md#timing-revision) and [timing comparison](docs/run.md#diagnosing-setup-and-hold-at-the-axi-boundary).

## IP performance and resource budgets

The project targets **30 frames/s** for 1280 × 720 to 640 × 360 mono8 preprocessing. The design clock target is **100 MHz (10 ns)** on the **XC7Z020-1**. The end-to-end frame deadline is 33.33 ms. The 2,000,000-cycle kernel budget uses 20 ms of that deadline at 100 MHz and leaves 13.33 ms for software and additional system overhead. The full-frame clean target of 1,250,000 cycles covers 921,600 source pixels at one scan cycle per byte, 230,400 map words at peak one per cycle and about 98,000 cycles for schedule setup, burst boundaries, pipeline drain and restart. These are evaluation limits for the final IP established during the grading revision.

| Resource | IP budget | Why this cap |
|---|---:|---|
| LUTs, including distributed RAM | 2,660 | Allocate 5% of the device's 53,200 LUTs for the arithmetic, DMA, register bank and control. The rest remains available for system integration and downstream logic. |
| Slice registers | 2,660 | Allocate 2.5% of 106,400 registers for the pipeline, counters and control. |
| DSP48E1 | 12 | The shared sampler has six products. Three frame-size products can use DSPs, leaving three DSPs of margin within the IP budget. |
| RAMB18 equivalents | 128 | Four parity banks each hold 57,600 × 8 bits. At 2,048 byte entries per 18 Kb primitive, the banks budget 116 halves. The remaining 12 halves cover the line and schedule memories and mapping overhead. The cap is below half of the device's 280 halves. |

For Yosys, total LUTs conservatively count one LUT per LUT1–LUT6 primitive and four LUTs per RAM32M. For routed Vivado, use the reported Slice LUTs total. One RAMB36 is two RAMB18 equivalents. See [AMD's XC7Z020 capacities](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM/PL-Resources-by-Device-Type) and [distributed RAM configurations](https://docs.amd.com/r/en-US/ug474_7Series_CLB/Distributed-RAM-SLICEM-Only). The [goal-versus-result table](results/summary.md#part-c-goal-versus-result) checks the budgets and records any implementation evidence.

## Evaluation

| Full frame, default pipeline | Cycles | Projected ms at 100 MHz | Minimum MHz for 30 fps |
|---|---:|---:|---:|
| Clean bus | 1,170,933 | 11.71 | 35.13 |
| Random gaps | 1,306,026 | 13.06 | 39.18 |
| Heavy stalls | 1,764,360 | 17.64 | 52.93 |

**The bottleneck is now the input scan.** The clean job spent 4,481 cycles preparing schedules, 921,626 resizing and 244,826 rectifying. Resize accounts for 78.7% of the frame because the serializer consumes one input byte per clock. The map path accepts a burst of 16 pixels at one per clock, followed by an address gap. Two measured start-to-start periods were 1,170,949 clocks each, including the test driver's counter reads and restart. [Per-job measurements](results/split/rtl.csv) include counters, transfer counts, barrier times and stalls.

The RTL transfers 2,304,000 payload bytes per benchmark frame, or 69.12 MB/s at 30 fps. The original four indexed loads add 921,600 logical byte reads per frame. That would bring the nominal total to 3,225,600 bytes. The mirror removes 28.6% of that logical traffic. HLS coalescing, alignment and memory-controller overhead can change physical bus traffic. No HLS speedup is inferred.

| Xilinx 7-series synthesis | LUT incl. RAM | Flip-flops | DSP48E1 | RAMB18 equivalents | Clean cycles |
|---|---:|---:|---:|---:|---:|
| [Split, default](results/split/area.txt) | 1,255 | 1,113 | 9 | 119 | 1,170,933 |
| [Compact](results/compact/area.txt) | 1,281 | 1,096 | 9 | 119 | 1,170,929 |

Yosys mapped the RTL with the memory segments preserved using `synth_xilinx -family xc7 -noiopad`. Each version maps to 56 RAMB36E1s and 7 RAMB18E1s. The default uses 42.5% of the XC7Z020's 280 half-block RAMs and 4.1% of its 220 DSPs. Each total includes 24 LUTs for six RAM32M primitives. These are synthesis estimates for the IP alone. [AMD device capacities](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM/PL-Resources-by-Device-Type) and [synthesis script](flow/synth.ys) define the comparison.

Splitting the sampler isolates bank selection and horizontal products. It costs 17 extra flip-flops and four clocks per frame. The [compact](results/compact/path.txt) and [split](results/split/path.txt) Yosys path diagnostics show a shorter modeled path after the change. Missing timing arcs make these diagnostics insufficient for a clock claim. The [Vivado comparison](results/part-c.md) reports routing and slacks for each environment. The most useful next experiment would be two input lanes and a correspondingly banked line buffer, because even a zero-cost remap would leave nearly the whole input scan.

## Where to inspect the evidence

| Question | Artifacts |
|---|---|
| What was proposed and what changed? | [Original outline](plans/initial_plan.md), [milestones](plans/milestones.md), [decisions](docs/decisions.md) |
| Can every permitted scale be scheduled? | [Independent integer oracle](tb/axis_tb.cpp), [232,540 axis pairs](results/axes.txt) |
| Do the algorithms agree? | [Python unit tests](results/unit.txt), [46 native cases](results/native.txt), [generator](model/vectors.py), [HLS testbench](tb/hls_tb.cpp) |
| Do stalls, completion and counts work? | [AXI testbench](tb/rtl_tb.cpp), [split log](results/split/rtl.txt), [compact log](results/compact/rtl.txt), [test protocol](plans/testbench.md) |
| Can another person rebuild it? | [Makefile](Makefile), [tool versions](results/tools.txt), [instructions](docs/run.md), [checksums](results/checksums.sha256) |

The project is a simulation and synthesis submission. It includes a tested reference backend and mock host tests. The [timing comparison](docs/run.md#diagnosing-setup-and-hold-at-the-axi-boundary) keeps the standalone IP assessment separate from a registered on-chip test fixture. A passing fixture alone leaves the standalone I/O contract unverified. Live ROS 2 traffic, a PYNQ overlay, physical DDR behavior and a PS-versus-PL board comparison remain outside the measured results.
