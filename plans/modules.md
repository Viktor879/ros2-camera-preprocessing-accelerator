# Module and interface contracts

The implemented RTL top is [camera_top.sv](../src/rtl/camera_top.sv). The core and handshakes use the rising edge of `clk`. The 100 input bits including synchronous `rst_n` go through falling-edge registers. Assert active-low reset with the bus quiescent across a falling edge followed by a rising edge. Deassert with the same input timing as the data bus. At 100 MHz the assumed 50% duty cycle provides nominal 5 ns half-cycles. The host must meet the 0.2 to 1.0 ns launch window, and data must stay stable from falling-edge sampling through the rising-edge handshake. There is one frame in flight. A pass transfers a token only when valid and ready are both high at an edge. All dimensions below are width × height. Python shapes reverse the order.

## Pixel arithmetic

For an input of size `Wi × Hi` and an intermediate `Wr × Hr`, output position `(x,y)` in the first pass uses `u=x·Wi/Wr` and `v=y·Hi/Hr`. The origin is the center of pixel (0,0). The second pass looks up `(u,v)` in the **resized** coordinate system at address `map_base + 4·(y·Wo+x)`.

For a source of size `W × H`, calculate

```text
U = floor(32 × clamp(u, 0, W-1))       V = floor(32 × clamp(v, 0, H-1))
i = U >> 5                              j = V >> 5
a = U & 31                              b = V & 31
I = min(i+1, W-1)                       J = min(j+1, H-1)
T = (32-a) P[j,i] + a P[j,I]           B = (32-a) P[J,i] + a P[J,I]
result = ((32-b) T + b B + 512) >> 10
```

The two passes round separately. Positive half ties round up. Neither horizontal blend is rounded. Integer coordinates at the border replicate the last pixel. The Python [reference](../model/reference.py) uses floating weights on the quantized grid. Binary fractions with denominator 32 are exact here.

| Quantity | Range | RTL representation |
|---|---:|---|
| Source pixel | 0–255 | 8 unsigned bits |
| Packed U and V | −32,768…32,767 each | Signed two's complement fields of 16 bits each with 5 fractional bits |
| U and V after clipping | 0–20,448 and 0–11,488 | 15 unsigned bits each in the map path |
| Fraction and complement | 0–31 and 1–32 | 5 and 6 bits |
| Horizontal weighted sums | 0–8,160 | 13 bits |
| Weighted sum including rounding | 0–261,632 | 18 bits, output takes bits 17 through 10 |
| Schedule distance and doubled remainder | Less than 1,280 and at most 1,278 | 11 and 12 bits |
| DMA word count | At most 230,400 | 20 bits |
| Internal bank offset | 0–57,599 | 16 bits |

The C++ baseline uses `uint16_t` for horizontal blends and `uint32_t` for the final sum. It clips the sign of each packed field before extracting the fraction. The RTL [sampler](../src/rtl/bilinear.sv) computes four products in parallel, adds each horizontal pair, multiplies by the vertical weights and rounds once.

## Host memory and register map

The CPU allocates **four distinct little-endian regions**. Every base must be a multiple of 64 bytes. Rows are contiguous with no padding. The host must check that the ranges neither intersect nor wrap past 4 GiB. The RTL checks base alignment and sizes. [driver.py](../host/driver.py) checks the other allocation conditions.

| Buffer | Frame bytes | Benchmark | Device access |
|---|---:|---:|---|
| Raw input | Wi·Hi | 921,600 | Read once in raster order |
| Resized image | Wr·Hr | 230,400 | Write once. Also copied into four local banks as pixels leave the sampler |
| Calibration map | 4·Wo·Ho | 921,600 | Read once in output order. Bits 15…0 carry U, bits 31…16 carry V |
| Output | Wo·Ho | 230,400 | Write once in output order |

Widths must be multiples of four. Input is at most 1280 × 720. Each of the intermediate and final images has width 4–640 and height 1–360. Both input axes must be **strictly larger** than their resized counterparts. Per-axis scale factors are the exact rational dimensions. The smallest supported reduction is 644/640 horizontally or 361/360 vertically. The largest factors are 1280/4 and 720/1. The output may have any supported shape independent of the intermediate.

[control_regs.sv](../src/rtl/control_regs.sv) implements an AXI4-Lite subset with 8 address bits, 32 data bits, a 4-bit write strobe and 2-bit responses. One pending write and one pending read are allowed. It captures AW and W independently in either order and holds B and R until accepted. Invalid offsets and writes while busy return SLVERR (2). Reads at the start edge observe the preceding state. Poll after the write response.

| Offset | Access | Meaning |
|---|---|---|
| `0x00` | W | Bit 0 starts one job while idle. The byte-0 strobe must be enabled. A zero write does nothing. |
| `0x00` | R | Bit 0 idle, bit 1 done, bit 2 error. Bits 5…4 give the state. Other bits read zero. |
| `0x04` | R | `0x43414D31` identifies this RTL interface |
| `0x10`, `0x14` | R/W | Input and intermediate DMA addresses |
| `0x18`, `0x1C` | R/W | Map and output DMA addresses |
| `0x20`, `0x24`, `0x28` | R/W | Input, intermediate and output geometry, each `(height << 16) OR width` |
| `0x30` | R | Start to final output B handshake in clocks |
| `0x34`, `0x38` | R | Resize and rectification clocks. Subtract both from total for preparation. |
| `0x3C`, `0x40` | R | Intermediate and final pixel handshakes |
| `0x44` | R | Busy clocks for which the 32-word write FIFO was full |

Configuration remains stable because writes are locked while processing. Done and error remain sticky through reads. A new accepted start clears the counters and status. Bad geometry or alignment produces immediate idle, done and error with no DMA. RRESP or BRESP errors and inconsistent RLAST set error. A faulted transfer drains the expected beats and the host discards its output. A missing response can hang the job. The host timeout retains ownership with the device. Do not recycle buffers until DMA has stopped. Counters wrap modulo 2³².

## Tasks and ordering

| Module | Receives | Emits | Sequencing and backpressure |
|---|---|---|---|
| [Controller](../src/rtl/camera_top.sv) | Start, configuration, schedule flags, scan end, write responses | Phase 0 idle, 1 prepare, 2 resize, 3 rectify. Launch pulses and counters | Both axes prepare concurrently. Pass 2 waits for input scan and intermediate acknowledgment. Done follows the final output acknowledgment. |
| [Axis scheduler](../src/rtl/axis_marks.sv) | Two 11-bit extents per axis, 11-bit x or 10-bit y | Six-bit entry per source position with emit flag and five-bit fraction | One setup cycle per position plus five per emitted mark. Synchronous reads advance with source pixels. |
| [Read DMA](../src/rtl/read_dma.sv) | Base, count, AXI R channel | One 32-bit word and valid | One burst outstanding. Backpressure reaches RREADY. Reused for the frame and the map. |
| [Window](../src/rtl/resize_window.sv) | 32-bit words, schedule tags | Four bytes and two five-bit fractions with valid | Serializes low byte first. Read-before-write line RAM and two left taps advance together. An empty serializer may prefetch one word while processing is paused. |
| [Mirror and map reader](../src/rtl/rectify_banks.sv) | Accepted intermediate bytes in pass 1, signed coordinate pairs in pass 2 | Four bytes in top-left, top-right, bottom-left, bottom-right order and two fractions | Clamp, address calculation and synchronous bank lookup use three stages. Delay the edge and parity metadata alongside the data. |
| [Sampler](../src/rtl/bilinear.sv) | Packed neighborhood and fractions | One byte, valid | Shared by the mutually exclusive passes. The default implementation has five register stages. The compact version has three. Both accept one neighborhood per enabled clock. |
| [Write DMA](../src/rtl/write_dma.sv) | One byte and valid | INCR bursts, one done pulse and an error flag | Packs four bytes per word. A 32-word FIFO lets the sampler continue while the preceding burst drains. Wait for the whole next burst before offering AW and W independently. |

AXI memory signals use 32-bit byte addresses and data, an 8-bit length minus one, size 2 (four bytes), INCR burst 1 and write strobes `1111`. Up to 16 beats form a burst. With 64-byte base alignment and only a short final burst, no request crosses a 4 KiB boundary. There is one outstanding read and one outstanding write, which may overlap. RLAST and WLAST identify the last beat. ID, locks, cache attributes, protection and QoS are omitted at this boundary. A wrapper must supply any required fixed sidebands, including single ID zero and nonexclusive access, when attaching an interconnect. There is no separate AXI4-Stream port, interrupt or DMA driver dependency.

## Why streaming resize works

At incoming column `i≥1`, the available window spans `i−1,i`. For the next destination column `j`, let `D = j·Wi − (i−1)·Wr`. Emit exactly when `D < Wr`. Then the left source index is `i−1` and the fraction is `floor(32D/Wr)`. On emission add `Wi−Wr` to D, otherwise subtract Wr. Starting D at zero avoids a multiplier. Five compare-and-subtract steps generate the fraction during setup. The vertical scheduler uses the same recurrence.

Strict reduction guarantees that the last source floor is at most `Wi−2` and no two outputs on an axis require the same pair. Marks at zero are invalid. Reading the previous row before overwriting the line therefore makes every required 2 × 2 neighborhood available using one 1280-byte delay. The first row and first column never consume stale taps. At 2:1 the fractions vanish and only the even lattice contributes. That case alone cannot test interpolation.

## How four banks handle arbitrary maps

Each cell contains one pixel. Select a bank with `2·(y mod 2)+(x mod 2)` and a cell with `320·floor(y/2)+floor(x/2)`. A 2 × 2 interior window always has four different parity pairs. An odd origin moves the even neighbor to the next cell or cell row. Edge replication selects the same sample twice instead of incrementing past an edge. The four 57,600-byte banks total 230,400 bytes. The fixed physical stride permits shifts by 8 and 6 in place of a general multiply. Each bank has four independent segments of 32,768, 16,384, 8,192 and 256 bytes. The read selector and selected memory update together on read enable. A stall freezes both.

Writing one bank in pass 1 and reading all four in pass 2 eliminates read/write conflicts. A producing task freezes when the writer FIFO fills. All valid bits, data, fractions, taps and parity metadata hold together until the pipeline advances. The output writer can drain independently. A full-frame barrier is essential because map entry zero may read the final intermediate row.

## HLS baseline

[camera.cpp](../src/hls/camera.cpp) provides a separate top `camera_hls` with four memory bundles, six scalar dimensions, AXI4-Lite control and an integer return code (0 success, 1 invalid size). The HLS tool generates its own address layout. The CAM1 register table applies only to the handwritten RTL.

In pass 1, load, resize and store are inside a DATAFLOW region with 64-byte streams between them. Pass 2 uses a 32-word map stream and a 64-byte output stream. Both regions run in sequence at the top. The second pass performs four indexed C++ loads on one intermediate port. Pipelining pragmas specify requested initiation intervals for sequential loads, stores and the resize loop. Actual HLS intervals and physical bus transactions require the vendor reports. The native simulation queue checks token balance and underflow but has no capacity or timing model.
