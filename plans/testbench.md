# Verification protocol

## Pass criteria

A case succeeds only if every expected output exists, no extra data was written, addresses and order are correct, and every byte equals the independent reference. The comparison tolerance is zero. The host and the hardware use an integer grid, so image similarity alone cannot establish correctness. A stalled or truncated frame fails the watchdog or a count check.

[reference.py](../model/reference.py) generates an origin-aligned raster with NumPy, clamps each coordinate, floors it to a multiple of 1/32 and evaluates floating-point weighted sums. It writes the rounded 8-bit intermediate before evaluating pass 2. The RTL uses a distance accumulator and a bit-serial fraction generator. The native baseline uses integer division for position tags. The reference uses neither hardware schedule.

## Layers

| Check | What runs | Recorded result |
|---|---|---|
| Arithmetic | [Five unit tests](../tb/test_reference.py) cover early-rounding errors, half ties, field order, clipping, exact rational locations and 1,024 fraction pairs. | [Unit log](../results/unit.txt) |
| Host | [Five mock tests](../tb/test_host.py) check padding, encoding, header retention, map construction, DMA synchronization, geometry, overlap, timeouts and errors. | [Unit log](../results/unit.txt) |
| HLS source | [Native C++ harness](../tb/hls_tb.cpp) runs resize alone, rectification with the golden intermediate, then the integrated top. FIFO underflow and residual tokens fail. Inverted expected bytes expose missing writes. Sentinels guard the unused tail. | [46 cases](../results/native.txt) |
| Bank addressing | [Bank test](../tb/bank_tb.cpp) writes two address patterns, permutes all reads and checks page transitions and output retention. | [Bank log](../results/bank.txt) |
| Coordinate generator | [Verilator unit test](../tb/axis_tb.cpp) compiles each RAM size, invokes it for every supported pair and reads each table entry. The oracle divides `32·j·source` by `destination` and checks the time to ready, mark location, fraction and final count. | [115,689,000 table entries](../results/axes.txt) |
| End to end | [AXI harness](../tb/rtl_tb.cpp) drives only top-level pins. Both build variants run the same seeded jobs. | [Default](../results/split/rtl.csv) and [compact](../results/compact/rtl.csv) |
| Synthesis | [Yosys](../flow/synth.ys) maps both versions to 7-series primitives. The report script rejects a failed structural check, missing BRAMs or incomplete jobs. | [Mapped resource comparison](../results/summary.md) |

The axis total combines 30,088,320 horizontal entries and 85,600,680 vertical entries. It is exhaustive over supported per-axis dimensions. The complete frame tests sample combinations of the two axes and map values.

## Frame set

[The generator](../model/vectors.py) uses seed 4523. Its manifest specifies the case name followed by Wi, Hi, Wr, Hr, Wo and Ho. Each generated directory contains exact raw `input.bin`, `map.bin`, `resized.bin` and `output.bin` files. The C++ [loader](../tb/cases.hpp) checks lengths, including unexpected trailing bytes.

| Inputs | Failure being tested |
|---|---|
| Ramp with identity, checkerboard with half shifts | Map order, x/y swap, rounding and a coordinate shift of one pixel |
| Four distinct corners, bottom-right only, signed field extremes | Replication, signed extension, clamping and reading older RAM contents |
| 8 × 2 to 4 × 1, 0.5 ties | Smallest frame, single-row border, exact half and short bursts |
| All 32 × 32 phase pairs, constant 255 | Precision lost between blends or overflow at full intensity |
| 52 × 31 to 36 × 19 to 28 × 17, plus 32 random geometries | Non-integer ratios, odd heights, burst tails, arbitrary map order and output shape |
| 640 × 360 to 636 × 359 | Consecutive valid windows almost every cycle, including a forced full FIFO in pass 1 |
| 1280 × 720 to 4 × 1 | All expected intermediate writes can retire while much input remains to be drained |
| Full radial, identity and shuffled maps | Production dimensions, maximum bank offsets, spatial locality independence and repeated starts |

The synthetic lens test renders a grid and rings through a radial model `r_d = r·(1 − 0.22 r²)` with radius normalized by the half diagonal. Rendering inverts that function by 28 bisection steps. The map applies the forward function to each desired output location. The geometric error metric is mean absolute difference from the undistorted test pattern sampled on the even lattice. Quantization, sharp edges and resampling leave residual error. The exact hardware comparison instead uses the two-pass reference.

## Bus checks

The bus driver changes inputs during the high phase, evaluates the falling-edge input registers and checks handshakes immediately before the next rising edge. Only static timing analysis checks physical delays. Each build executes 46 distinct inputs plus nine additional jobs. These cover two injected response faults and recovery, a stressed near-unity frame, two consecutive restarts, gaps and stress for the full radial map, and stress for the shuffled map.

- Lite writes separate address from data in both orders. The driver checks byte strobes, delayed responses, invalid offsets, illegal geometry, misaligned bases, configuration changes and attempted restart during processing.
- The memory model checks the next legal address, transfer size and burst length on each request, as well as the 4 KiB rule. It verifies write strobes and WLAST, permits data before AW, and checks that held VALID payloads stay stable.
- Each expected byte is counted. Transfers outside a region, extra bursts, early map requests and early or late done fail. A new frame can start without a hardware reset. A 12-million-clock watchdog catches hangs.
- The harness checks the phase cycle sum against the elapsed time from command execution to the final output B handshake. It checks the last intermediate B and the last input beat separately. Status is polled over AXI4-Lite. The final cycle counter also detects hidden response timing errors.
- One job injects a read SLVERR and another injects output write SLVERR. Data is still supplied to test draining and the sticky error. A real host discards these frames. No recovery from a malformed peer that fails to return required beats is claimed.

## Timing and resource method

The C++ bus driver uses std::mt19937 with the seed in each CSV row. It advances one DUT clock per step. These synthetic service models test sensitivity to memory delays. They leave physical DDR behavior unmeasured.

| Profile | Memory behavior |
|---|---|
| clean | Accept available addresses and writes, supply the next read beat and write response as soon as the protocol allows. One outstanding request per direction. |
| gaps | Permit AR and AW independently on 7/8 of eligible cycles, W and new R beats on 3/4. Insert 0–5 read-delay clocks and 0–12 response-delay clocks. |
| stress | Same address and W probabilities, require at least one data beat before accepting AW, allow new R beats on 1/2 of eligible cycles and add 12 read-delay clocks. B delay is 28 clocks and 101 on each pass's final response. Pause W for another 768 clocks during resize for the near-unity case or rectification for the full cases. |

A valid read beat remains asserted until accepted. Changes in pipeline timing also shift the pseudo-random stream relative to handshakes. Use the clean pair to isolate the register-stage cost. The three profiles do not constitute a worst-case guarantee.

For clock `f` in Hz and measured cycles `C`, latency is `C/f`, ideal kernel rate is `f/C` and the clock required for 30 fps is `30C`. The consecutive-start measurement includes the simulated driver's polling and restart overhead. Each CSV reports separate read/write overlap counts, peak consecutive map handshakes, full FIFO clocks, response cycles and exact byte counts. A value of zero in `start_period` means no immediate repeat was requested. The target is 10 ns, corresponding to 3,333,333 whole clocks per 30 fps frame.

Yosys reports primitive counts after synthesis. LUT totals sum LUT1 through LUT6. Flip-flops sum FD cells. RAMB18 equivalents count RAMB18 plus twice RAMB36. LUT RAM remains separate. The path excerpts preserve warnings about missing timing information. A vendor implementation with complete constraints is needed for actual timing closure.
