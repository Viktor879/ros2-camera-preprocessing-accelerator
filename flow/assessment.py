"""Evaluate the submitted RTL against the performance and IP budgets."""
import csv
from evidence import comparisons, read_cells, summary_line, totals
import hashlib
import json
import re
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
               "rtl_constraints.rpt", "rtl_constraints.xdc", "rtl_run.tsv", "rtl_paths.tsv")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def routed_inputs(context="ooc"):
    """Fingerprint the RTL, top selection and flow that generated the XDC."""
    paths = sorted(Path("src/rtl").glob("*.sv")) + [Path("flow/route.tcl")]
    if context == "registered":
        paths.append(Path("flow/camera_timing_shell.sv"))
    return {p.as_posix(): sha(p) for p in paths}


def update_checksums(folder):
    (folder / "part-c.md").write_text(comparisons(folder))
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
    return totals(read_cells(folder / "split")[0])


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


def recorded_route(folder, context="ooc"):
    path = folder / ("registered" if context == "registered" else "vivado") / "run.json"
    if not path.exists():
        return None
    summary = json.loads(path.read_text())
    if (summary.get("context") != context or summary["inputs"] != routed_inputs(context)
            or summary["reports"] != {name: sha(path.parent / name) for name in ROUTE_FILES}):
        raise ValueError("Vivado evidence does not match this RTL/flow or the committed reports")
    return summary


def route_description(folder, route):
    if route["routed"]:
        return "Fully routed with zero routing errors"
    text = (folder / "vivado/rtl_route.rpt").read_text()
    match = re.search(r"nets with antennas/islands[.\s]*:\s*([\d,]+)", text, re.I)
    if match:
        return f"{match.group(1)} nets flagged as antennas/islands"
    return "Routing check failed"


def update_readme(folder):
    """Refresh the two implementation results without altering source reports."""
    path = Path("README.md")
    begin, end = "<!-- CAM1 measurements -->", "<!-- End CAM1 measurements -->"
    head, left, rest = path.read_text().partition(begin)
    _, right, tail = rest.partition(end)
    if not (left and right):
        raise ValueError("Missing README measurement markers")
    reg = recorded_route(folder, "registered")
    ip = recorded_route(folder)
    cycles, period = benchmark_cycles(folder)
    lines = ["## Implementation results", "",
             "The default split design targets **30 frames/s** at **100 MHz** on the XC7Z020-1. "
             "Both variants passed 55 RTL jobs each. The default matched 2,364,188 intermediate "
             "bytes and 1,926,968 output bytes exactly.", ""]
    lines.extend([summary_line(folder, "results/"), ""])
    if reg and reg["closed"]:
        t = reg["timing"]
        hz = 1e9/reg["period_ns"]
        lines.extend([f"**Registered timing fixture.** Vivado fully routed the accelerator with "
                      f"on-chip input and output registers at **{hz/1e6:g} MHz**, with "
                      f"{t['wns']:+.3f} ns setup slack and {t['whs']:+.3f} ns hold slack. "
                      "[Timing report](results/registered/rtl_timing.rpt) · "
                      "[Route status](results/registered/rtl_route.rpt)", "",
                      f"The [simulated clean start interval](results/split/rtl.csv) was "
                      f"{period:,} cycles, which projects to **{hz/period:.2f} frames/s** at "
                      f"that clock. Heavy stalls took {cycles['stress']:,} cycles, or "
                      f"{1000*cycles['stress']/hz:.2f} ms per job (**{hz/cycles['stress']:.2f} frames/s** "
                      "by reciprocal latency). These are kernel projections. Physical DDR, ROS 2 "
                      "and live camera throughput remain unmeasured.", ""])
    elif reg:
        lines.extend(["The registered fixture failed at least one implementation check. "
                      "See the [timing report](results/registered/rtl_timing.rpt).", ""])
    if ip:
        t = ip["timing"]
        decision = ("All implementation checks passed at the tested period." if ip["closed"] else
                    "**Standalone timing remains unverified.**")
        lines.extend([f"**Standalone IP.** {route_description(folder, ip)}. "
                      f"The timing report shows {t['wns']:+.3f} ns setup and {t['whs']:+.3f} ns hold. "
                      f"{decision} [Timing report](results/vivado/rtl_timing.rpt) · "
                      "[Route status](results/vivado/rtl_route.rpt)", ""])
    if ip and reg:
        lines.extend(["| Resource | IP budget | [Standalone](results/vivado/rtl_utilization.rpt) | "
                      "[IP + fixture](results/registered/rtl_utilization.rpt) |",
                      "|---|---:|---:|---:|"])
        for name, limit in RESOURCE_LIMITS.items():
            lines.append(f"| {name} | {limit:,} | {ip['utilization'][name]:,} | "
                         f"{reg['utilization'][name]:,} |")
        lines.append("")
    lines.append("[Part C goal versus result](results/summary.md#part-c-goal-versus-result) · "
                 "[Timing and memory changes](docs/decisions.md#timing-revision)")
    path.write_text(head + begin + "\n" + "\n".join(lines) + "\n" + end + tail)


def render_assessment(folder):
    cycles, period = benchmark_cycles(folder)
    conditional_hz = 1e9 / TARGET_NS
    required_hz = TARGET_FPS * max(period, *cycles.values())
    route = recorded_route(folder)
    registered = recorded_route(folder, "registered")
    table = [
        BEGIN, "## Part C goal versus result", "", summary_line(folder), "",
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
        add_limit(name, limit, value, "[Text](split/area.txt) and [JSON](split/stat.json)", "synthesis")
    frequency_goal = "100 MHz / 10.000 ns"
    assumed = (f"{conditional_hz / period:.2f} frames/s repeated clean and "
               f"{conditional_hz / cycles['stress']:.2f} frames/s inferred from stress latency "
               "at 100 MHz")
    # Keep the physical implementation and the standalone OOC contract separate.
    if registered is not None:
        t = registered["timing"]
        ok = registered["closed"] and registered["period_ns"] <= TARGET_NS
        table.append(f"| Clock with registered I/O | {frequency_goal} | "
                     f"{1000/registered['period_ns']:.2f} MHz, WNS {t['wns']:+.3f} ns, "
                     f"WHS {t['whs']:+.3f} ns, TNS {t['tns']:.3f} ns, THS {t['ths']:.3f} ns, "
                     f"WPWS {t['wpws']:+.3f} ns. [Timing](registered/rtl_timing.rpt) | "
                     + ("Met in fixture" if ok else "Target unconfirmed") + " |")
        flags = sum(registered["coverage"].values())
        physical_ok = registered["routed"] and not flags
        route_label = "Fully routed, no routing errors" if registered["routed"] else "Routing check failed"
        table.append("| Registered routing and constraints | Complete, zero flags | "
                     f"{route_label}, {flags} constraint flags. [Route](registered/rtl_route.rpt) "
                     "and [checks](registered/rtl_constraints.rpt) | "
                     + ("Met" if physical_ok else "Check failed") + " |")
        for name, limit in RESOURCE_LIMITS.items():
            add_limit(f"IP + fixture {name}", limit, registered["utilization"][name],
                      "[Vivado](registered/rtl_utilization.rpt)", "including fixture")
        if registered["closed"]:
            hz = 1e9 / registered["period_ns"]
            table.append(f"| Kernel projection at registered clock | ≥ {TARGET_FPS} frames/s | "
                         f"{hz/period:.2f} frames/s clean, {hz/cycles['stress']:.2f} frames/s "
                         "from stressed single-job latency. [Cycles](split/rtl.csv) | "
                         + ("Meets modeled goal" if hz >= required_hz else "Below target") + " |")
    if route is None:
        table.append(f"| Standalone IP clock on `{PART}` | {frequency_goal} | "
                     "Vivado implementation pending. [Yosys](split/path.txt) has incomplete timing arcs. | Unverified |")
    else:
        t = route["timing"]
        status = ("Met" if route["closed"] and route["period_ns"] <= TARGET_NS else
                  "Routing failed" if not route["routed"] else "Target unconfirmed")
        table.append(f"| Standalone IP clock on `{PART}` | {frequency_goal} | "
                     f"{1000/route['period_ns']:.2f} MHz constraint, WNS {t['wns']:+.3f} ns, "
                     f"WHS {t['whs']:+.3f} ns, TNS {t['tns']:.3f} ns, THS {t['ths']:.3f} ns, "
                     f"WPWS {t['wpws']:+.3f} ns. [Timing](vivado/rtl_timing.rpt) | {status} |")
        errors = route_description(folder, route)
        flags = sum(route["coverage"].values())
        table.append("| Standalone routing and constraints | Complete, zero flags | "
                     f"{errors}, {flags} constraint flags. [Route](vivado/rtl_route.rpt) and "
                     "[checks](vivado/rtl_constraints.rpt) | "
                     + ("Met" if route["routed"] and not flags else "Check failed") + " |")
        for name, limit in RESOURCE_LIMITS.items():
            add_limit(f"Standalone IP {name}", limit, route["utilization"][name],
                      "[Vivado](vivado/rtl_utilization.rpt)", "utilization only")
    if route and route["closed"]:
        hz = 1e9 / route["period_ns"]
        table.append(f"| Standalone kernel projection | ≥ {TARGET_FPS} frames/s | "
                     f"{hz/period:.2f} frames/s clean and {hz/cycles['stress']:.2f} stressed | "
                     + ("Meets modeled goal" if hz >= required_hz else "Below target") + " |")
    else:
        table.append(f"| Standalone kernel projection | ≥ {TARGET_FPS} frames/s | {assumed} | Conditional |")
    if registered:
        table.extend(["", "The [timing fixture](../flow/camera_timing_shell.sv) puts synchronous "
                      "launch and capture registers around the complete IP. Its total utilization "
                      "includes these registers and their feedback logic. Comparing the total with "
                      "the IP budget checks whether even this larger build fits. The fixture tests "
                      "timing only. Frame rates combine the routed clock, when verified, with "
                      "separate RTL bus simulations. No live DDR or camera rate was measured."])
    if route and not route["routed"]:
        table.extend(["", "**Standalone limitation.** Vivado flagged the out-of-context routing. "
                      "Timing margins from that run are diagnostic. The registered build cannot "
                      "certify the standalone [I/O assumptions](../docs/decisions.md#timing-revision). "
                      "Inspect the affected nets in the integrated design and rerun routing and "
                      "timing checks with the actual clock tree before deployment."])
    for variant, run, name in (("vivado", route, "Standalone IP"), ("registered", registered, "Registered fixture")):
        if run is None:
            continue
        raw = folder / variant
        with (raw / "rtl_paths.tsv").open() as f:
            groups = list(csv.DictReader(f, delimiter="\t"))
        margins = ", ".join(f"{r['group']} {float(r['slack_ns']):+.3f} ns"
                            for r in groups if r["delay"] == "min" and r["slack_ns"] != "NA")
        missing = ", ".join(run["missing_path_groups"])
        table.extend(["", f"**{name} hold slack** by [path group]({variant}/rtl_paths.tsv) "
                      f"was {margins or 'unavailable'}. "
                      + (f"Missing groups include {missing}. " if missing else "")
                      + f"[Run details]({variant}/rtl_run.tsv) include the slacks before post-route optimization."])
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
    lines = after.splitlines()
    for variant in ("split", "compact"):
        counts = totals(read_cells(folder / variant)[0])
        for i, line in enumerate(lines):
            if line.startswith(f"| [{variant}]({variant}/area.txt) |"):
                cells = line.split("|")
                cells[2:6] = [f" {n:,} " for n in counts]
                lines[i] = "|".join(cells)
    after = "\n".join(lines).replace("| Sampler | LUT1–6 |", "| Sampler | LUT incl. RAM |") + "\n"
    after = after.replace("Distributed memories are listed separately in the raw reports.",
                          "Total LUTs include four LUTs per RAM32M.")
    path.write_text(before + render_assessment(folder) + after)
    update_checksums(folder)
    update_readme(folder)
