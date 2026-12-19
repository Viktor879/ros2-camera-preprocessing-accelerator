# Short class demonstration

Open [the offline viewer](../results/CAM1_Demo.html) in a browser. It embeds the two raw RTL captures as grayscale PNGs. No ROS, FPGA, network or server is required for this replay. The timing controls rescale recorded cycle counts. The two image arrays stay fixed.

## 1. Show the problem

“Look at the outside columns of the grid. They're bowed in the first image and straight in the second. We start with a 1280 by 720 grayscale camera frame and reduce it to 640 by 360. Our FPGA then uses a precomputed map to correct the distortion. We want to finish one frame within 33 milliseconds.”

Mention that this is a synthetic test pattern with a known radial distortion. A real deployment needs a calibration for the actual camera.

## 2. Inspect one real output byte

Start at the default output coordinate **(92, 61)**. Click another location or use the arrow keys to move one pixel. Reload the file to return to the example.

“The map word at this output pixel is `0x09380E90`. Its low half encodes 116.5 and its high half encodes 73.75. We fetch 63 and 249 from the first row, then 249 and 249 from the next. The horizontal results are 156 and 249. Three quarters of the way down, the value is 225.75. Rounding gives 226, exactly the byte that came back on the hardware write bus.”

The viewer regenerates the analytic coordinates and checks all 230,400 output samples against the displayed intermediate. The independent Python model and bus-level harness are the primary verification.

## 3. Explain why the memory design matters

“Our original HLS version uses four indexed loads for this sample. We can avoid those external reads because the resized frame needs only 230,400 bytes. We split it into banks for even and odd rows and columns. Any two adjacent rows and columns give us a different bank for each of the four pixels. That lets us read all four at once, even if the next map coordinate is far away.”

Use [the raw CSV](../results/split/rtl.csv) to point out that identity, lens and shuffled maps all take 1,170,933 clocks with clean bus service. The Yosys mapping of the default design uses 119 of 280 RAMB18 equivalents on the target family member. This is the principal resource tradeoff.

## 4. Challenge the frame-rate claim

Choose **Heavy stalls**. At 100 MHz the replay shows 17.64 ms. Lower the clock to **50 MHz**. It becomes 35.29 ms, which misses 30 fps. At **53 MHz** the same job takes about 33.29 ms, with almost no host margin.

“Our measured result is a cycle count. Under the heavy-stall model, the kernel needs about 52.93 MHz for 30 frames per second. The deadline also depends on actual DDR delays and the time ROS spends handling messages. We would need board measurements to claim end-to-end real time.”

## Likely questions

| Question | Answer |
|---|---|
| Why bilinear resize if half size just selects even pixels? | The general engine also handles fractional reductions. The 52 × 31 to 36 × 19 case tests that path. All 1,024 fractional x/y combinations appear in a remap test. |
| Why keep the intermediate in DDR? | It lets us isolate resize from remap bugs and preserves the original PS contract. At 30 fps those writes cost 6.912 MB/s of payload. |
| Can the two passes overlap? | An unconstrained map can ask for the last row first. Inside each pass, reads, computation and writes overlap. Overlapping successive frames would need extra storage or changed ownership. |
| How do you know a deadlock didn't pass verification? | The harness checks expected addresses, burst lengths, total bytes, pixel counters and final write responses. A 12-million-cycle watchdog fails unfinished frames. |
| What would you improve first? | Resize scans one byte per clock and consumes nearly 79% of clean time. Two source lanes with a banked prior row are the next experiment. |
| Why report zero mismatches and nonzero image error? | Hardware exactly matches the specified algorithm. The ideal grid existed before distortion and resampling, which can lose detail. |
