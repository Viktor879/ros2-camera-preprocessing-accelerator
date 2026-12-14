> **Historical outline.** The original project plan follows. The [README](../README.md) and [module contracts](modules.md) describe the final implementation, including the banked RTL and separate HLS baseline.

# Real-Time ROS 2 Camera Preprocessing Accelerator

## 1. Project Team

- Chaoyuan Pan
- Manish Nadella

## 2. IP Definition

We will design a Vitis HLS accelerator that resizes and rectifies grayscale camera frames for a ROS 2 perception pipeline. The processing system (PS) receives a camera frame, makes it available in shared DDR memory, and starts the accelerator. The programmable logic (PL) resizes the distorted input image, then rectifies the resized image using a precomputed calibration map. When the accelerator finishes, the PS publishes the output with the original frame timestamp.

Our first benchmark will use a 1280 × 720 `mono8` input, a 640 × 360 resized intermediate, and a 640 × 360 rectified output. Our target is 30 frames per second. Each image is stored in row-major order with one unsigned byte per pixel.

### Mathematical operations

**Pass 1 — Resize.** For resized pixel `(x, y)`, the source coordinate in the input image is `(x × W_in / W_resize, y × H_in / H_resize)`. We use origin-aligned scaling and bilinear interpolation.

**Pass 2 — Rectify.** Each entry `map[y, x]` gives the coordinate `(u, v)` in the **resized, distorted image** from which to sample final output pixel `(x, y)`. The PS generates the map offline for this specific resize convention, calibration, and output geometry. It reuses the map for frames with the same configuration.

```python
for y in range(H_resize):
    for x in range(W_resize):
        u = x * W_in / W_resize
        v = y * H_in / H_resize
        resized[y, x] = sample_u8(frame, u, v)

for y in range(H_out):
    for x in range(W_out):
        u, v = calibration_map[y, x]
        output[y, x] = sample_u8(resized, u, v)
```

Both passes use the same `sample_u8` operation. Clamp `(u, v)` to the source image and round each coordinate down to a multiple of 1/32 pixel. Let `a` and `b` be the resulting horizontal and vertical fractions. Let `p00`, `p10`, `p01`, and `p11` be the top-left, top-right, bottom-left, and bottom-right source pixels, replicating the edge pixel when necessary.

```text
top    = (1 - a) × p00 + a × p10
bottom = (1 - a) × p01 + a × p11
result = floor((1 - b) × top + b × bottom + 0.5)
```

Each pass retains precision through the weighted sum, then writes the rounded 8-bit result. The calibration map stores one 32-bit word per output pixel. Bits `[15:0]` hold `u` and bits `[31:16]` hold `v`, each encoded as a signed 16-bit integer in units of 1/32 pixel. The PS clamps coordinates to the resized image before encoding them.

### Why accelerate this operation?

The benchmark requires 230,400 resize evaluations and 230,400 rectification evaluations per frame, or 13.824 million bilinear evaluations per second at 30 fps. The FPGA can compute the top and bottom blends in parallel and pipeline successive pixels. Resize can reuse adjacent input rows. Rectification presents the harder memory problem because successive map entries may request distant source pixels. We will measure whether those reads limit frame throughput.

## 3. IP Architecture

The PS allocates four distinct shared-DDR buffers: input image, resized intermediate, calibration map, and output image. One start command processes one frame. The baseline has two sequential passes. The intermediate writer stores the complete resized frame in DDR. Once its writes complete, the controller starts rectification. This lets the rectifier access any valid source coordinate, including a row near the end of the resized frame.

### Interface contracts

Let `N = W_in × H_in`, `R = W_resize × H_resize`, and `O = W_out × H_out`. The image buffers contain `N`, `R`, and `O` bytes respectively. The calibration map contains `4 × O` bytes.

| Producer → consumer | Interface | Payload and transfer rule |
| --- | --- | --- |
| ROS 2 subscriber → PS driver | Host memory | One `mono8` image with width, height, row stride, and timestamp. The driver copies active pixels into tightly packed input rows and retains the timestamp. |
| PS driver ↔ frame controller | AXI4-Lite control/status registers | The PS writes four DDR base addresses and three width/height pairs, then asserts start while the IP is idle. The controller latches the configuration and exposes idle and done status. |
| Controller → pass modules | Internal start enables and stable configuration signals | Pass 1 starts the frame reader, resize module, and intermediate writer together. Pass 2 starts the map reader, rectifier, and output writer together. Each receives the dimensions and addresses it uses. |
| Input DDR → frame reader → resize | AXI4 memory-mapped burst reads, then an 8-bit HLS FIFO | The reader sends exactly `N` pixels in row-major order. Resize consumes the input and retains the adjacent rows needed for interpolation. |
| Resize → intermediate writer → resized DDR | 8-bit HLS FIFO, then AXI4 memory-mapped writes | Resize emits exactly `R` pixels in raster order. The writer stores them at consecutive byte addresses beginning at `resized_base`. |
| Intermediate writer → controller | Internal completion signal | The writer signals completion after all intermediate writes receive their AXI write responses. The controller then enables pass 2. |
| Map DDR → map reader → rectifier | AXI4 memory-mapped burst reads, then a 32-bit HLS FIFO | The reader sends exactly `O` packed coordinate pairs. Entry `k` identifies the source coordinate for output pixel `k` in raster order. |
| Rectifier ↔ resized DDR | AXI4 memory-mapped indexed reads | For each map entry, the rectifier reads the four neighboring samples using byte addresses `resized_base + row × W_resize + column`. It associates the returned samples with that entry. |
| Rectifier → output writer → output DDR | 8-bit HLS FIFO, then AXI4 memory-mapped writes | The rectifier emits exactly `O` pixels in map order. The writer stores them at consecutive addresses beginning at `output_base`. |
| Output writer → controller → PS publisher | Internal completion signal, AXI4-Lite status, then host memory | After all output writes receive their responses, the controller asserts done. The PS synchronizes the output buffer for CPU access and publishes the rectified image with its output dimensions and original timestamp. |

**Backpressure and ownership.** A producer waits when its FIFO is full. A consumer waits when its FIFO is empty. Counters advance only on successful transfers, and configured widths determine row boundaries. The PS synchronizes input and map data for device access before start and reuses the buffers only after done.

### Incremental verification and evaluation

1. **Resize alone.** Compare the intermediate DDR image pixel-for-pixel with a Python reference using a ramp, a checkerboard, and an image with distinct corner values.
2. **Rectify alone.** Supply a known intermediate frame. An identity map must reproduce it exactly. A half-pixel shift tests the interpolation weights. Coordinates at the bottom-right corner test edge replication.
3. **Integrated IP.** Compare every output pixel against the two-pass reference in C simulation and RTL co-simulation. Exercise memory stalls and check pixel counts, ordering, and the timing of done relative to the final write response.
4. **Performance.** Report cycles per frame, clock frequency, resource use, and sustained throughput. On hardware, measure kernel execution separately from ROS 2 receive-to-publish latency and compare against a PS-only run on the same frames.

The intermediate DDR buffer gives us a direct way to isolate failures: if the resized image matches the reference, we can investigate the map reader and rectifier independently. If profiling shows that indexed reads dominate runtime, we will evaluate a row cache and measure its effect on external reads and frame time.
