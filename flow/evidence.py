"""Cross-check the two Yosys formats and the saved Vivado measurements."""
import hashlib
import json
import re
from pathlib import Path


def read_cells(directory):
    """Compare the full hierarchy, excluding only module instances."""
    raw = (directory / 'area.txt').read_text()
    _, found, hierarchy = raw.rpartition('=== design hierarchy ===')
    if not found or 'Count including submodules' not in hierarchy:
        raise ValueError(f'{directory}/area.txt lacks the whole-design statistics')
    _, found, block = hierarchy.partition(' cells\n')
    if not found:
        raise ValueError(f'{directory}/area.txt lacks a cell table')
    rows = block.split(' submodules\n', 1)[0].splitlines()
    pairs = [s.split() for s in rows if len(s.split()) == 2 and s.split()[0].isdigit()]
    area = {name: int(n) for n, name in pairs}
    design = json.loads((directory / 'stat.json').read_text())['design']
    stats = {k: v for k, v in design['num_cells_by_type'].items() if not k.startswith('$paramod')}
    delta = sorted(k for k in set(area) | set(stats) if area.get(k) != stats.get(k))
    if delta or not area or len(area) != len(pairs) or sum(area.values()) != design['num_cells']:
        raise ValueError(f'{directory}: area.txt and stat.json disagree on {delta or "cell total"}')
    other = [k for k in stats if k.startswith(('RAM', 'SRL', 'LUT', 'DSP'))
             and k not in ('RAM32M', 'RAMB18E1', 'RAMB36E1', 'DSP48E1')
             and not re.fullmatch(r'LUT[1-6]', k)]
    if other:
        raise ValueError(f'Unaccounted technology primitives: {other}')
    return area, stats


def totals(c):
    logic = sum(c.get(f'LUT{i}', 0) for i in range(1, 7))
    memory = 4 * c.get('RAM32M', 0)
    registers = sum(n for k, n in c.items() if k.startswith('FD'))
    bram = c.get('RAMB18E1', 0) + 2 * c.get('RAMB36E1', 0)
    return logic + memory, registers, c.get('DSP48E1', 0), bram


def summary_line(folder, root=''):
    c, _ = read_cells(folder / 'split')
    lut, ff, dsp, ram = totals(c)
    mem = 4 * c.get('RAM32M', 0)
    return (f"**Split synthesis.** [Text]({root}split/area.txt) and [JSON]({root}split/stat.json) "
            f"agree on **{lut:,} LUTs** ({lut-mem:,} logic + {mem} distributed RAM), "
            f"**{ff:,} flip-flops**, {dsp} DSP48E1s and {ram} RAMB18 equivalents. "
            f"[Cell counts and Vivado results]({root}part-c.md)")


def comparisons(folder):
    from assessment import (RESOURCE_LIMITS, TARGET_NS, TARGET_FPS, benchmark_cycles,
                            recorded_route, routed_inputs, sha, route_description)
    from route_report import assess_run
    cycles, period = benchmark_cycles(folder)
    runs = {}
    lines = ['# Part C · Clock, throughput and resource evidence', '',
             '[Full goal comparison](summary.md#part-c-goal-versus-result) · '
             '[Budget rationale](../README.md#ip-performance-and-resource-budgets) · '
             '[RTL measurements](split/rtl.csv)', '',
             '## Clock and throughput', '',
             'The split accelerator targets 30 frames/s at 100 MHz (10 ns). '
             'The Yosys path excerpts lack timing arcs. Only Vivado results appear below.', '',
             '| Vivado build | Constraint | Setup WNS | Hold WHS | Routing | 10 ns goal |',
             '|---|---:|---:|---:|---|---|']
    for mode, name, label in [('registered', 'registered', 'Registered I/O'), ('ooc', 'vivado', 'Standalone IP')]:
        run = recorded_route(folder, mode)
        if run is None:
            if (folder / name).exists():
                raise ValueError(f'Incomplete Vivado evidence: {name}')
            lines.append(f'| {label} | — | — | — | No run | Unverified |')
            continue
        if run != assess_run(folder / name, routed_inputs(mode), run['period_ns'], mode):
            raise ValueError(f'{name}/run.json disagrees with the underlying reports')
        runs[name] = run
        t = run['timing']
        routing = route_description(folder, run) if mode == 'ooc' else (
            'Fully routed, zero errors' if run['routed'] else 'Routing check failed')
        status = 'Met' if run['closed'] and run['period_ns'] <= TARGET_NS else 'Unverified'
        lines.append(f"| [{label}]({name}/rtl_timing.rpt) | {run['period_ns']:.3f} ns | "
                     f"{t['wns']:+.3f} ns | {t['whs']:+.3f} ns | [{routing}]({name}/rtl_route.rpt) | {status} |")
    if 'registered' in runs and runs['registered']['closed']:
        hz = 1e9 / runs['registered']['period_ns']
        lines += ['', f"The [registered fixture](../flow/camera_timing_shell.sv) places launch and capture "
                  f"registers around the IP. At its verified {hz/1e6:g} MHz, the simulated clean start interval "
                  f"of {period:,} cycles projects to **{hz/period:.2f} frames/s**. "
                  f"One stressed job takes {cycles['stress']:,} cycles "
                  f"({cycles['stress']*1e3/hz:.3f} ms, **{hz/cycles['stress']:.2f} frames/s** by reciprocal latency). "
                  f"The slower projection {'meets' if hz >= TARGET_FPS * max(period, cycles['stress']) else 'misses'} "
                  f"the {TARGET_FPS} frames/s target. DDR service, ROS 2 and camera throughput on hardware remain unmeasured."]
    if 'vivado' in runs and not runs['vivado']['routed']:
        lines += ['', '**Standalone routing failed.** Positive timing margins are diagnostic until the IP routes '
                  'cleanly. The registered build establishes timing only in its own launch and capture environment.']
    lines += ['', '## Resource budgets', '',
              '| Source | LUT incl. RAM | FF | DSP48E1 | RAMB18 equiv. | Budget check |',
              '|---|---:|---:|---:|---:|---|']
    limits = list(RESOURCE_LIMITS.values())

    def values(ns):
        return ' | '.join(f'{n:,}' for n in ns)

    def row(title, ns):
        status = 'Within' if all(n <= limit for n, limit in zip(ns, limits)) else 'Exceeded'
        lines.append(f'| {title} | {values(ns)} | {status} |')

    lines.append(f'| IP limit | {values(limits)} | — |')
    cells = {}
    for variant in ('split', 'compact'):
        cells[variant] = read_cells(folder / variant)
        for file, counts in zip(('area.txt', 'stat.json'), cells[variant]):
            row(f'[Yosys {variant} · {file}]({variant}/{file})', totals(counts))
    for name, run in runs.items():
        label = 'Vivado IP + fixture' if name == 'registered' else 'Vivado IP only'
        row(f'[{label}]({name}/rtl_utilization.rpt)', [run['utilization'][k] for k in RESOURCE_LIMITS])
    lines += ['', 'Vivado and Yosys map the RTL independently. The Vivado fixture total includes '
              'the surrounding registers and feedback logic. The budget check only compares resource use.',
              '', '## Reproducing the synthesis counts', '',
              'For each variant, [synth.ys](../flow/synth.ys) writes both reports from the same mapped design '
              'in consecutive commands. [synth.sh](../flow/synth.sh) selects the sampler. '
              'Compare `=== design hierarchy ===` in the text with `design.num_cells_by_type` in JSON. '
              'Both include the memory submodules. Count each block once.', '',
              '| Primitive | Split text | Split JSON | Compact text | Compact JSON |',
              '|---|---:|---:|---:|---:|']
    pairs = [*cells['split'], *cells['compact']]
    for k in sorted(set().union(*pairs)):
        if k.startswith(('LUT', 'FD', 'DSP', 'RAM')):
            lines.append(f'| `{k}` | '+values([c.get(k, 0) for c in pairs])+' |')
    for variant, (c, _) in cells.items():
        lut, ff, dsp, ram = totals(c)
        logic = ' + '.join(str(c.get(f'LUT{i}', 0)) for i in range(1, 7))
        ffs = ' + '.join(f'{c[k]:,} {k}' for k in sorted(c) if k.startswith('FD'))
        lines += ['', f"**{variant.title()}** · LUT1–6 plus RAM32M = {logic} + 4 × {c.get('RAM32M', 0)} "
                  f"= **{lut:,} LUTs**. {ffs} = **{ff:,} FFs**. "
                  f"{c.get('RAMB18E1', 0)} + 2 × {c.get('RAMB36E1', 0)} = **{ram} RAMB18 equivalents**."]
    sources = sorted(Path('src/rtl').glob('*.sv')) + [Path('flow/synth.sh'), Path('flow/synth.ys')]
    fingerprint = hashlib.sha256(''.join(f'{sha(p)}  {p}\n' for p in sources).encode()).hexdigest()
    lines += ['', '## Reproduction and file identity', '',
              'Run `make synth synth-compact` to regenerate both pairs under `build/` and `build/compact/`. '
              'Run `make evidence` for a full rebuild of the simulation and Yosys results. '
              'Run `make verify` to check the saved results. '
              'The [report generator](../flow/report.py) strips trailing whitespace before saving outputs. '
              '[Tools](tools.txt) · [Individual file hashes](checksums.sha256)', '',
              f'RTL and synthesis inputs, SHA-256 of the ordered checksum lines · `{fingerprint}`', '']
    for variant in cells:
        for name in ('area.txt', 'stat.json'):
            lines.append(f'- [{variant}/{name}]({variant}/{name}) · `{sha(folder / variant / name)}`')
    return '\n'.join(lines)+'\n'
