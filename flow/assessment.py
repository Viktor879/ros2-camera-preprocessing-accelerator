"""Evaluate the submitted RTL against the performance and IP budgets."""
import csv
import hashlib
import json
from pathlib import Path

PART = "xc7z020clg484-1"
TARGET_NS = 10.0
TARGET_FPS = 30
CYCLE_LIMITS = {"clean": 1_250_000, "gaps": 2_000_000, "stress": 2_000_000}
RESOURCE_LIMITS = {"LUTs (logic + memory)": 2_660, "Registers": 2_660,
                   "DSP48E1": 12, "RAMB18 equivalents": 128}
BEGIN = "<!-- Begin Part C assessment -->"
END = "<!-- End Part C assessment -->"
ROUTE_FILES = ("rtl_timing.rpt", "rtl_utilization.rpt", "rtl_route.rpt",
               "rtl_constraints.rpt", "rtl_ooc.xdc", "rtl_run.tsv")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def routed_inputs():
    """Fingerprint the RTL, top selection and flow that generated the XDC."""
    paths = sorted(Path("src/rtl").glob("*.sv")) + [Path("flow/route.tcl")]
    return {p.as_posix(): sha(p) for p in paths}


def update_checksums(folder):
    roots = ("src", "model", "host", "flow", "tb")
    paths = [Path("Makefile"), Path("requirements.txt"), Path("requirements-tools.txt")]
    paths.extend(path for root in roots for path in Path(root).rglob("*")
                 if path.is_file() and "__pycache__" not in path.parts)
    entries = [(path.as_posix(), sha(path)) for path in paths]
    entries.extend(("results/" + path.relative_to(folder).as_posix(), sha(path))
                   for path in folder.rglob("*")
                   if path.is_file() and path.name != "checksums.sha256")
    (folder / "checksums.sha256").write_text("".join(
        f"{value}  {name}\n" for name, value in sorted(entries)))


def synthesis_counts(folder):
    cells = json.loads((folder / "split/stat.json").read_text())["design"]["num_cells_by_type"]
    # The checked-in xc7 mapping uses RAM32M for the write FIFO. UG474
    # assigns it four LUTs. Refuse to silently omit a new LUTRAM/SRL type.
    other_memory = [name for name in cells
                    if name.startswith(("RAM", "SRL"))
                    and name not in {"RAM32M", "RAMB18E1", "RAMB36E1"}]
    if other_memory:
        raise ValueError(f"Update the resource accounting for {other_memory}")
    logic_luts = sum(cells.get(f"LUT{i}", 0) for i in range(1, 7))
    return (logic_luts + 4 * cells.get("RAM32M", 0),
            sum(n for name, n in cells.items() if name.startswith("FD")),
            cells.get("DSP48E1", 0),
            cells.get("RAMB18E1", 0) + 2 * cells.get("RAMB36E1", 0))


def benchmark_cycles(folder):
    with (folder / "split/rtl.csv").open(newline="") as source:
        rows = [row for row in csv.DictReader(source) if row["case"] == "full_lens"]
    if not rows or any(row["result"] != "PASS" or int(row["mismatches"]) for row in rows):
        raise ValueError("Expected completed, bit-exact full_lens benchmarks")
    counts = {profile: max(int(r["cycles"]) for r in rows if r["profile"] == profile)
              for profile in CYCLE_LIMITS}
    period = max(int(r["start_period"]) for r in rows if r["profile"] == "clean")
    if period < counts["clean"]:
        raise ValueError("Expected a measured consecutive-start period")
    return counts, period


def recorded_route(folder):
    path = folder / "vivado/run.json"
    if not path.exists():
        return None
    summary = json.loads(path.read_text())
    if (summary["inputs"] != routed_inputs()
            or summary["reports"] != {name: sha(path.parent / name) for name in ROUTE_FILES}):
        raise ValueError("Vivado evidence does not match this RTL/flow or the committed reports")
    return summary


def render_assessment(folder):
    cycles, period = benchmark_cycles(folder)
    conditional_hz = 1e9 / TARGET_NS
    required_hz = TARGET_FPS * max(period, *cycles.values())
    route = recorded_route(folder)
    table = [
        BEGIN, "## Part C goal versus result", "",
        "The limits below apply to the default split RTL. "
        "The [README](../README.md#ip-performance-and-resource-budgets) explains the allocations.",
        "",
        "| Criterion | Goal | Measured or derived result | Status |",
        "|---|---:|---|---|",
    ]

    def add_limit(name, limit, value, evidence, method):
        headroom = limit - value
        status = f"Met ({method})" if headroom >= 0 else f"Exceeded ({method})"
        table.append(f"| {name} | ≤ {limit:,} | **{value:,}** {evidence}, "
                     f"{headroom:+,} headroom | {status} |")

    for profile, limit in CYCLE_LIMITS.items():
        add_limit(f"Full-frame {profile} latency (cycles)", limit, cycles[profile],
                  "[RTL CSV](split/rtl.csv)", "RTL simulation")
    add_limit("Repeated clean start-to-start period (cycles)", CYCLE_LIMITS["clean"], period,
              "[RTL CSV](split/rtl.csv)", "RTL simulation")
    for (name, limit), value in zip(RESOURCE_LIMITS.items(), synthesis_counts(folder)):
        add_limit(name, limit, value, "[Yosys counts](split/stat.json)", "synthesis")
    frequency_goal = "100 MHz / 10.000 ns"
    assumed = (f"{conditional_hz / period:.2f} frames/s repeated clean and "
               f"{conditional_hz / cycles['stress']:.2f} frames/s inferred from stress latency "
               "at 100 MHz")
    if route is None:
        table.append(f"| Routed clock on `{PART}` | {frequency_goal} | "
                     "Vivado implementation pending. [Yosys path excerpt](split/path.txt) "
                     "has missing timing arcs. | Unverified |")
        table.append(f"| Kernel throughput | ≥ {TARGET_FPS} frames/s | {assumed} | Conditional |")
    else:
        timing = route["timing"]
        ns = route["period_ns"]
        meets_clock = route["closed"] and ns <= TARGET_NS
        status = ("Met (routed IP)" if meets_clock else
                  "Below target" if route["closed"] else "Timing or routing criteria unmet")
        slack = (f"WNS {timing['wns']:+.3f} ns, TNS {timing['tns']:.3f} ns, "
                 f"WHS {timing['whs']:+.3f} ns, THS {timing['ths']:.3f} ns, "
                 f"WPWS {timing['wpws']:+.3f} ns")
        table.append(f"| Routed clock on `{PART}` | {frequency_goal} | "
                     f"{1000/ns:.2f} MHz constraint, {slack}. "
                     "[Timing report](vivado/rtl_timing.rpt) | " + status + " |")
        if route["closed"]:
            hz = 1e9 / ns
            rates = (f"{hz / period:.2f} frames/s repeated clean and "
                     f"{hz / cycles['stress']:.2f} frames/s inferred from stress latency "
                     f"at the routed {hz/1e6:.2f} MHz clock")
            status = "Meets test-profile target" if hz >= required_hz else "Below target"
        else:
            rates, status = assumed, "Conditional"
        table.append(f"| Kernel throughput | ≥ {TARGET_FPS} frames/s | {rates} | {status} |")
        for name, limit in RESOURCE_LIMITS.items():
            add_limit(f"Placed and routed {name}", limit, route["utilization"][name],
                      "[Vivado utilization](vivado/rtl_utilization.rpt)", "implementation")
        failures = {name: n for name, n in route["coverage"].items() if n}
        coverage = ", ".join(f"`{name}` = {n}" for name, n in failures.items()) or "zero flags"
        routing = "fully routed with zero route errors" if route["routed"] else "routing check failed"
        table.extend(["", f"Vivado {route['tool']} out-of-context result for `camera_top` "
                      f"was {routing}. Constraint checks found {coverage}. "
                      "[Route status](vivado/rtl_route.rpt) and "
                      "[constraint checks](vivado/rtl_constraints.rpt)."])

    table.extend(["", f"The largest reported stress job uses {cycles['stress']:,} cycles. "
                  f"Together with the repeated clean period, these measurements require at least "
                  f"**{required_hz/1e6:.3f} MHz** for {TARGET_FPS} frames/s in the tested bus "
                  "profiles. Frame rates exclude ROS 2, driver overhead beyond the test harness "
                  "and physical DDR service. The stress throughput uses one-frame latency.",
                  END])
    return "\n".join(table)


def refresh_assessment(folder):
    path = folder / "summary.md"
    before, sep, tail = path.read_text().partition(BEGIN)
    _, end, after = tail.partition(END)
    if not (sep and end):
        raise ValueError("Expected the Part C assessment markers in results/summary.md")
    path.write_text(before + render_assessment(folder) + after)
    update_checksums(folder)
