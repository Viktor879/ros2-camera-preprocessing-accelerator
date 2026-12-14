# Build order and acceptance tests

| Step | Build | Evidence required to move on |
|---|---|---|
| 1 | Define the two independent samplers | Hand-calculated corners, ties, signed fields and non-integer scales pass in Python. |
| 2 | Separate the HLS resize and remap paths | Compare each pass independently to golden byte files. Count tokens before joining them. |
| 3 | Build the RTL coordinate and blend pipelines | Exercise fractional coordinates, all interpolation phases, the last sample and row transitions. |
| 4 | Connect burst reader, packer and response tracking | Exercise split control writes, partial bursts, stable payloads under stalls and both completion barriers. |
| 5 | Compare the banked implementation to the baseline | Vary the map from identity to random, change dimensions between starts, compare every intermediate and final byte. |
| 6 | Evaluate the target size | Record per-stage and repeated job periods, transaction counts, traffic and a resource report. Separate clock assumptions from measurements. |
| 7 | Check repeatability | Regenerate evidence from a clean tree and reconcile the README with the implemented interfaces. |

The historical proposal is [initial_plan.md](initial_plan.md). The [module contracts](modules.md) and [test protocol](testbench.md) describe the delivered design. An optional later step is a board run, with separate accelerator and ROS message timestamps.
