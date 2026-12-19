"""Run Vivado and optionally publish the compact reports and assessment."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import mkdtemp

from assessment import PART, RESOURCE_LIMITS, ROUTE_FILES, refresh_assessment, routed_inputs, sha

CONSTRAINT_CHECKS = (
    "no_clock", "unconstrained_internal_endpoints", "loops",
    "no_input_delay", "no_output_delay", "partial_input_delay", "partial_output_delay",
)
TIMING_FIELDS = ("wns", "tns", "setup_fail", "setup_total",
                 "whs", "ths", "hold_fail", "hold_total",
                 "wpws", "tpws", "pulse_fail", "pulse_total")


def timing_summary(text):
    header = re.search(r"(?m)^\s*WNS\(ns\).*WHS\(ns\).*WPWS\(ns\).*?$", text)
    if not header:
        raise ValueError("Missing Vivado design timing totals")
    for line in text[header.end():].splitlines():
        if not line.strip() or set(line.strip()) <= {"-", " ", "\t"}:
            continue
        numbers = [float(token) for token in line.split()]
        if len(numbers) == len(TIMING_FIELDS) and all(map(math.isfinite, numbers)):
            return dict(zip(TIMING_FIELDS, numbers))
        break
    raise ValueError("Incomplete Vivado design timing totals")


def resource_summary(text):
    # 7-series utilization table. Newer report formats may use CLB as the name.
    used = {}
    for line in text.splitlines():
        columns = [column.strip() for column in line.split("|")]
        if len(columns) < 4 or not re.fullmatch(r"[\d,]+(?:\.\d+)?", columns[2]):
            continue
        label = columns[1].rstrip("* ")
        used.setdefault(label, float(columns[2].replace(",", "")))

    def get(*labels):
        for label in labels:
            if label in used:
                return used[label]
        raise ValueError(f"Missing Vivado utilization row {labels[0]}")

    counts = (get("Slice LUTs", "CLB LUTs"), get("Slice Registers", "CLB Registers"),
              get("DSPs"), 2 * get("Block RAM Tile"))
    if not all(value.is_integer() for value in counts):
        raise ValueError("Unexpected fractional resource count")
    return dict(zip(RESOURCE_LIMITS, map(int, counts)))


def assess_run(out, inputs, period, context):
    fields = dict(line.split("\t", 1) for line in (out / "rtl_run.tsv").read_text().splitlines())
    if fields["part"].lower() != PART or not math.isclose(float(fields["period_ns"]), period):
        raise ValueError(f"Vivado did not analyze {PART} at the requested period")
    if fields.get("context") != context:
        raise ValueError("Wrong implementation context")
    with (out / "rtl_paths.tsv").open() as f:
        details = list(csv.DictReader(f, delimiter="\t"))
    sampled = {(r["group"], r["delay"]) for r in details
               if r["slack_ns"] != "NA" and math.isfinite(float(r["slack_ns"]))}
    missing = [f"{g}/{k}" for g in ("input", "internal", "output")
               for k in ("min", "max") if (g, k) not in sampled]
    timing = timing_summary((out / "rtl_timing.rpt").read_text())
    constraints = (out / "rtl_constraints.rpt").read_text()
    coverage = {}
    for name in CONSTRAINT_CHECKS:
        match = re.search(rf"\bchecking\s+{name}\s*\((\d+)\)", constraints, re.IGNORECASE)
        if match is None:
            raise ValueError(f"Missing Vivado constraint check {name}")
        coverage[name] = int(match[1])
    setup, hold = (float(fields[key]) for key in ("setup_slack_ns", "hold_slack_ns"))
    if (not all(math.isfinite(value) for value in (setup, hold))
            or abs(setup - timing["wns"]) > 0.002 or abs(hold - timing["whs"]) > 0.002
            or not all(timing[key] > 0 for key in ("setup_total", "hold_total", "pulse_total"))):
        raise ValueError("Timing path results are missing or inconsistent with the timing summary")
    routed = fields["fully_routed"] == "1" and fields["route_errors"] == "0"
    passing_slacks = min(setup, hold, timing["wpws"]) >= 0
    zero_violations = not any(timing[k] for k in (
        "setup_fail", "hold_fail", "pulse_fail", "tns", "ths", "tpws"))
    counts = resource_summary((out / "rtl_utilization.rpt").read_text())
    if counts["RAMB18 equivalents"] == 0 or counts["DSP48E1"] == 0:
        raise ValueError("Camera memories or DSPs missing in implemented design")
    return {
        "context": context, "missing_path_groups": missing,
        "tool": fields["tool"], "part": PART, "period_ns": period,
        "inputs": inputs, "reports": {name: sha(out / name) for name in ROUTE_FILES},
        "timing": timing, "coverage": coverage, "routed": routed,
        "closed": routed and passing_slacks and zero_violations and not any(coverage.values()) and not missing,
        "utilization": counts,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vivado", default="vivado")
    parser.add_argument("--registered", action="store_true")
    parser.add_argument("--publish", action="store_true", help="refresh the tracked results")
    args = parser.parse_args()
    tool = shutil.which(args.vivado)
    if not tool:
        parser.exit(1, f"Vivado unavailable. Load the NYU xilinx module or set VIVADO.\n")
    tool = os.path.abspath(tool)
    part = os.environ.get("PART", PART)
    period = float(os.environ.get("PERIOD_NS", "10.0"))
    if part.lower() != PART or not math.isfinite(period) or period <= 0:
        parser.exit(1, f"Part C evidence requires PART={PART} and a positive PERIOD_NS.\n")
    context = "registered" if args.registered else "ooc"
    inputs = routed_inputs(context)
    parent = Path("build/vendor").resolve()
    parent.mkdir(parents=True, exist_ok=True)
    out = Path(mkdtemp(prefix="camera_top-", dir=parent))
    print(f"Vivado report directory: {out}", flush=True)
    env = dict(os.environ, CAM1_ROUTE_OUTPUT=str(out), PART=PART, PERIOD_NS=str(period), CAM1_CONTEXT=context)
    subprocess.run([tool, "-mode", "batch", "-source", str(Path("flow/route.tcl").resolve())],
                   cwd=out, env=env, check=True)
    if inputs != routed_inputs(context):
        raise RuntimeError("Source changed during implementation. Re-run the flow.")
    summary = assess_run(out, inputs, period, context)
    report_json = json.dumps(summary, indent=2) + "\n"
    (out / "run.json").write_text(report_json)
    timing = summary["timing"]
    state = "PASS" if summary["closed"] else "FAIL"
    print(f"{state}: routed {1000/period:.2f} MHz {context} check, "
          f"WNS={timing['wns']:+.3f} ns, WHS={timing['whs']:+.3f} ns")
    print((out / "rtl_paths.tsv").read_text())
    if summary["missing_path_groups"]:
        print("Unconfirmed timing groups", summary["missing_path_groups"])
    if args.publish:
        dest = Path("results/registered" if args.registered else "results/vivado")
        dest.mkdir(parents=True, exist_ok=True)
        for name in ROUTE_FILES:
            shutil.copyfile(out / name, dest / name)
        (dest / "run.json").write_text(report_json)
        refresh_assessment(Path("results"))
        print(f"Updated results/summary.md and {dest}/ with the completed run")
    # A completed run can be recorded even if timing failed. The report retains FAIL.


if __name__ == "__main__":
    main()
