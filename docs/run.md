# Reproduction and integration

Run from the repository root in a path without spaces. The [checked-in evidence](../results/summary.md) is readable without installing anything. Simulation needs no board, proprietary license, camera or network service.

## Inspect or rebuild

For a file integrity check, run `python3 flow/verify.py` before editing the project. This checks the included source and evidence hashes. It does not re-run the design.

For Linux x86-64 with GNU Make, Bash, Perl, Python 3.12, a C++17 compiler and archiver, use the tested tool packages. A virtual environment keeps them isolated.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements-tools.txt
make verify
make reproduce
```

If Verilator and Yosys are already installed, install just `requirements.txt` instead. The scripts prefer the system commands and otherwise use `verilator-cli` and `yowasp-yosys`. To select the packaged tools explicitly, use `make reproduce VERILATOR=verilator-cli YOSYS=yowasp-yosys`. See [versions from the recorded run](../results/tools.txt). A different tool version may produce different mapping counts. PyPI tool wheels depend on the host platform. The native C++ path is also suitable for a Mac with a compiler and NumPy. Use `make quick CXX=clang++` if needed.

| Target | Work and principal output |
|---|---|
| `make quick` | Python unit tests, 46 generated input sets, standalone and integrated native C++. See `build/native.txt`. |
| `make test` | Quick tests plus the default Verilator bus regression. See `build/rtl.csv`. |
| `make axes` | Exhaustive one-dimensional RTL schedule tests. See `build/axes.txt`. |
| `make compact` | Same AXI tests with `SPLIT_BLEND=0`. See `build/compact/rtl.csv`. |
| `make synth`, `make synth-compact` | 7-series mapping, structural check, area, partial path diagnostics and full tool log under the respective build directories. |
| `make demo` | Fresh capture and a self-contained `build/CAM1_Demo.html`. |
| `make reproduce` | Both RTL pipelines, both synthesis passes, axis and native tests, plots, demo and validated [summary](../results/summary.md) equivalent under `build/evidence/`. |
| `make evidence` | Rebuild and refresh the versioned `results/` files after the checks pass. Review the README if counts change. |
| `make clean` | Remove generated `build/` only. |

For debugging, run `make vectors` then `build/baseline build/vectors noninteger` after the native executable is built. The name selects a row in `build/vectors/manifest.txt`. A mismatch reports the stage and first differing byte. For RTL, start by finding the failing job in the console. Inspect the address sequence, counts and intermediate before looking at map order. The stress jobs are deterministic for the recorded seeds.

## NYU EDA server and optional AMD checks

The [course server guide](https://sdrangan.github.io/hwdesign/docs/support/nyuremote/launching.html) describes the NYU setup. The example below uses a tcsh login, an existing `uv` installation and a working course account. In the project directory, use a Python environment with NumPy. If your course environment is already active and includes NumPy, skip creation and activation.

```tcsh
uv venv --python 3.12 .venv
source .venv/bin/activate.csh
uv pip install -r requirements.txt
make quick
module load /home/shared/modules/xilinx
vitis -version
vivado -version
make csim
make hls
make cosim COSIM_CASE=noninteger
```

The vendor stages are optional and independent of the checked-in results. They require the appropriate AMD installation and license. [HLS Tcl](../flow/hls.tcl) targets `camera_hls` and starts a fresh project for each command. `make csim` runs all baseline cases with vendor streams. `make hls` adds synthesis. `make cosim` includes both stages and co-simulates the selected case. For a longer benchmark, use `make cosim COSIM_CASE=full_lens`. `make export` packages the HLS baseline. Never run these targets concurrently because they share a project directory.

### Record Part C implementation evidence

From a checkout of the submitted RTL on the EDA server, run these commands. This flow needs Python's standard library and Vivado. The HLS targets above are independent.

```tcsh
module load /home/shared/modules/xilinx
make route-evidence
make verify
```

[The RTL flow](../flow/route.tcl) places and routes `camera_top` out of context for `xc7z020clg484-1`. The default target is 10 ns. The XDC models a synchronous host and DDR boundary with input delays of 0.2 to 1.0 ns, output delays of −0.2 to 1.0 ns and no false-path exceptions. These are IP interface assumptions. A board integration must constrain the actual PS/PL system.

`make route` runs Vivado and writes a fresh work directory under `build/vendor/` with a generated XDC and setup, hold, pulse width, route and utilization reports. `make route-evidence` also publishes the compact reports under `results/vivado/` and updates the Part C table and checksums. A completed run with a negative slack or a constraint problem records a failed assessment. If operating at a slower clock, set `PERIOD_NS` to the period actually tested. The table still compares it with the original 10 ns target.

Commit the two Vivado report folders, `README.md`, `results/summary.md`, `results/part-c.md` and `results/checksums.sha256` together. If the route was run from an exported snapshot on ECS, copy those back into the matching checkout and run `make verify` there. Keep the Vivado logs and working files under `build/`. The project does not include a PYNQ bitstream. HLS reports describe the indexed-memory baseline. Vivado reports from this flow describe the banked RTL.

See [NYU's EDA server guide](https://sdrangan.github.io/hwdesign/docs/support/nyuremote/launching.html) and [AMD's timing-summary command reference](https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing_summary).

## Host and ROS 2

[The calibration example](../host/example.json) contains synthetic numbers. Use actual measured intrinsics and distortion coefficients for a camera. `source_hw`, `resized_hw` and `output_hw` are pairs of height and width. The intrinsics list contains fx, fy, cx, cy in pixels. The distortion list contains k1, k2, p1, p2, k3. [make_map.py](../host/make_map.py) evaluates radial and tangential distortion of each desired output ray, translates into raw source coordinates and scales into the intermediate lattice before clamping and packing. This helper assumes no camera-axis rotation. Supply an external inverse map for stereo rectification or another camera model.

```bash
python3 -m host.make_map host/example.json build/camera_map.bin
python3 -m host.ros2_node --help
```

With ROS 2 sourced, and `rclpy`, `sensor_msgs` and NumPy available in the same interpreter, run the reference backend. The following remaps the input and output topics.

```bash
python3 -m host.ros2_node --config host/example.json --map build/camera_map.bin --ros-args -r image_raw:=/camera/image_raw -r image_rect:=/camera/image_rect
```

Each single-threaded callback copies active mono8 bytes, discards row padding and publishes a tightly packed image with the original header. The map is reused. Use an exact source shape matching the configured input. The node publishes images only. If a downstream node consumes CameraInfo, supply matching corrected intrinsics separately.

For future board integration, connect the control slave to PS MMIO and the memory manager to a compatible PS DDR port through the proper width, protocol and clock adapters. Supply the omitted fixed sidebands listed in [the interface contract](../plans/modules.md). Expose a CAM1-compatible register block, its clock and synchronized reset in a tested overlay with matching hardware metadata. The optional `--overlay` and `--ip` flags select that instance via PYNQ. The baseline HLS register map is different. The hardware backend checks the CAM1 signature and requires four nonoverlapping aligned physical buffers below 4 GiB.

Measure the hardware cycle counter separately from callback time. Warm the map, replay identical frames, check output bytes, and record kernel clocks and receive-to-publish times over multiple frames. Use the CPU backend on the same machine for a fair system comparison. A timeout means DMA ownership may still be active. Stop and reset the device before freeing or reusing those buffers.

## Repository scope

The source distribution contains the RTL, HLS, host code, tests, flow scripts and compact evidence. Generated vectors, objects, waveforms, caches, vendor projects and full tool logs stay in ignored directories. The [final course instructions](https://sdrangan.github.io/hwdesign/docs/projects/final.html) ask for the public repository URL. Keep the README, plans, referenced files and results visible on the submitted branch.

### Diagnosing setup and hold at the AXI boundary

Run `make route-evidence` and then `make registered-evidence` sequentially with the Xilinx module loaded. Run `make verify` last. Retain the two report folders, the flow sources, the summary and checksums together. Work with a fresh results directory for each version of the timing flow. The scripts reject evidence from a different source revision.

- The primary run in `results/vivado/` times the original 10 ns standalone IP interface. Its provisional clock origin is BUFGCTRL_X0Y0 and partition pins may be placed across the slice range. These are evaluation assumptions. The final system must use its own floorplan. A fixed signal or a constant output may have no movable partition pin.
- The second run in `results/registered/` places the same RTL in a clock-only top level. On-chip flip-flops launch 100 input bits including synchronous reset and capture the 173 output bits, some of which are constants. Their feedback keeps the paths observable to synthesis. Vivado chooses the clock placement. This experiment checks timing between actual sequential elements. The feedback does not implement an AXI master or a functional test. No bitstream is generated. The updated RTL simulation checks the falling-edge capture and all rising-edge transfers. The interface requires the input window and clock duty cycle documented in [the timing revision](decisions.md#timing-revision).
- The implementation tries up to three post-route hold optimization passes when hold slack is negative and setup has margin. It stops on closure or lack of WHS progress. The two full timing summaries include all paths with no exceptions. The before and after values are in `rtl_run.tsv`. See [UG904](https://docs.amd.com/r/2026.1-English/ug904-vivado-implementation/Available-Physical-Optimizations).
- In each `rtl_paths.tsv`, min is hold and max is setup. Input, internal and output rows select boundary-to-core, core-to-core and core-to-boundary paths. Feedthrough is optional since direct combinational paths may be absent. Missing required groups prevent a pass. Inspect the full summary for failing endpoints, total slack and pulse-width checks. A failed standalone result remains failed even if a registered environment closes.

The two implementation targets refresh the README measurements and the Part C table from the report files. The integrity check covers the sources and saved results. A passing checksum check by itself does not establish timing closure.

## Cross-checking Part C

Run `make verify` with Python 3.9 or newer. It compares the whole-design primitive counts
in each Yosys text/JSON pair, re-reads saved Vivado results, and checks the goal table
and [resource calculations](../results/part-c.md). A successful verification means
the records agree. Read the separate timing decision for each implementation.
`make evidence` regenerates the simulations and both Yosys mappings. Use the Vivado
targets above to regenerate implementation data after RTL changes.
