# Design choices and changes from the proposal

[The graded outline](../plans/initial_plan.md) came from [the team's original commit](https://github.com/Viktor879/ros2-camera-preprocessing-accelerator/blob/bac043262d69d1409caa44cf8f74ca983f3f67b7/plan.md). The final specification preserves the two stages, team, benchmark, coordinate grid, four host buffers, completion barrier and per-pass rounding. [The README](../README.md) is authoritative for the delivered design.

## Where to keep the intermediate

| Option | Can the first map entry sample the final row? | Cost and consequence |
|---|---|---|
| Four indexed external reads | Yes | Minimal on-chip image storage. The HLS baseline issues four logical fetches per pixel from one intermediate pointer. Locality and bus service determine throughput. |
| Rolling row cache | Only with an explicit displacement bound, source replay or DDR fallback | Attractive for a known lens. A general user-supplied map can jump anywhere. No such bound is part of this contract. |
| Four parity banks plus the DDR copy | Yes, once pass 1 has retired | Preserves a readable intermediate and gives all neighboring samples in one lookup. The cost is 230,400 on-chip bytes with fixed maximum geometry. |

The final RTL uses the third option. A single dual-port RAM would need multiple read cycles per arbitrary 2 × 2 window. Parity banking gives one independent read per bank and no data replication inside the local image. This trades BRAM for predictability and keeps the PS-visible intermediate for diagnosis. A second full-sized mirror for frame overlap would roughly double image storage, so the implementation accepts one frame at a time.

The outline proposed the Vitis HLS flow. Its [baseline implementation](../src/hls/camera.cpp) retains the indexed DDR reads and HLS streams. A separate, hand-written RTL implementation makes bus-level verification and 7-series technology mapping reproducible without proprietary tools. The RTL uses an elastic serializer, registered pipeline stages and a packed output FIFO. Its AXI4-Lite map belongs to that implementation. The measured RTL is independent of code generation from HLS.

## Why specialize the schedule but retain general interpolation?

A 2:1-only block could discard every other column and row without doing any weighted arithmetic. It would fail for 52 × 31 to 36 × 19. An online division per pixel would add avoidable work. Instead, two setup engines compute small fraction tables once per job. The default benchmark spends 4,481 clocks on setup, about 0.38% of total latency. The strict-downsize and width restrictions keep one source traversal, one prior line and full 32-bit write strobes. Upsampling or odd byte row lengths would need another scheduling or packing rule.

## A result that changed the implementation

An early look at the compact interpolation path exposed a bank-selection multiplexer feeding horizontal arithmetic on the same modeled path. The default adds a register boundary after sample selection and another after the four products. Both configurations remain buildable through `SPLIT_BLEND`. In the same synthesis flow the [compact diagnostic](../results/compact/path.txt) reports a latest modeled arrival of 7,878 tool units and the [split diagnostic](../results/split/path.txt) reports 3,302. The tool lacks timing arcs for some primitives. These values motivate a routed comparison. The maximum frequency is still unknown.

The split implementation added 17 discrete flip-flops, used 26 fewer LUT primitives and added four clean-frame clocks. The implementation retains one input neighborhood per enabled clock. The dominant cost is reading the entire input at one byte per cycle. If the design needs a higher frame rate, two adjacent source lanes are a more promising next experiment than further shortening the setup schedule.

## A boundary condition exposed by the tests

At the largest legal reduction, only four intermediate pixels are required. In the [large_stride test](../results/split/rtl.csv), their write response arrived at clock 3,615. The final input read beat arrived at 943,398. Reusing the read engine immediately after that write would abandon most of the input stream. The controller records the acknowledgment separately and also waits for the input scan to finish. The first map request was accepted at 943,404. The opposite order occurs on the full benchmark.

## Scope and attribution

The course's [AI-assisted workflow](https://sdrangan.github.io/hwdesign/docs/projects/ai_workflow.html) informed this build. AI assistance extended the original outline into code, tests and documentation. The included runs cover the reference, native C++, host mocks, clocked RTL and Yosys synthesis. They do not certify calibration for a particular camera or include board measurements. The [vendor scripts](run.md) are provided for additional validation. No third-party image dataset or precompiled camera IP is needed.

## Timing revision

The preceding standalone implementation failed hold at the AXI input. The reported worst path from `s_axi_wdata[19]` to `regs/d_reg[19]/D` had 0.275 ns of data delay and 1.647 ns of clock skew. The registered trial also stopped at placement with REQP-1962 on the pixel RAM cascade. These observations motivated two independent RTL changes.

- The input registers in [camera_top](../src/rtl/camera_top.sv) capture the entire incoming bus on the falling edge. At a nominal 10 ns period, an upstream source launches at 0 ns, changes the interface within 0.2 to 1.0 ns and holds it through the 10 ns handshake. The nominal capture is at 5 ns. Both rising-to-falling and falling-to-rising paths must meet setup and hold under actual skew. There is no multicycle or false-path exception. A source that can change its signals late in the high phase requires new timing analysis. A generic AXI handshake alone does not guarantee this interface timing.
- Each [parity bank](../src/rtl/rectify_banks.sv) uses four smaller synchronous memories. The largest has 15 address bits. This removes the need for the 64K × 1 cascade that triggered the ADDR15 check and avoids rounding every bank to 65,536 entries. A registered page index selects the matching read data without adding a pipeline clock. The single-bank test checks all addresses twice and exercises back-to-back reads across each boundary.

The input stage costs 100 falling-edge registers in the Yosys netlist. The two 55-job RTL regressions preserve the previous burst, count and cycle traces. These results verify the logic under the timing assumptions. The routed results and their coverage are assessed separately in [Part C](../results/summary.md#part-c-goal-versus-result).
