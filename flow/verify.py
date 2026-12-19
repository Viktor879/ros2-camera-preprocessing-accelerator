"""Byte verification of the recorded sources and evidence. Requires only Python."""
import hashlib
from pathlib import Path
files=Path('results/checksums.sha256').read_text().splitlines()
if not files:
    raise SystemExit('missing file list')
for line in files:
    expected, name=line.split('  ',1)
    if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=expected:
        raise SystemExit('modified file: '+name)
print(f'PASS {len(files)} source and result checksums')

from assessment import render_assessment, recorded_route
from evidence import comparisons, read_cells, totals, summary_line

folder = Path('results')
report = (folder / 'summary.md').read_text()
readme = Path('README.md').read_text()
if comparisons(folder) != (folder / 'part-c.md').read_text():
    raise SystemExit('Part C evidence table is stale')
if render_assessment(folder) not in report or summary_line(folder, 'results/') not in readme:
    raise SystemExit('README or assessment disagrees with the evidence')
for variant in ('split', 'compact'):
    counts = totals(read_cells(folder / variant)[0])
    columns = ' | '.join(f'{n:,}' for n in counts)
    if f'| [{variant}]({variant}/area.txt) | {columns} |' not in report:
        raise SystemExit('Mapping table disagrees with ' + variant)
    print(f'PASS {variant} area.txt = stat.json | LUTs, FFs, DSPs, RAMB18: {columns}')
for mode in ('registered', 'ooc'):
    run = recorded_route(folder, mode)
    if run:
        t = run['timing']
        print(f"Verified {mode} reports | {1000/run['period_ns']:.2f} MHz target | "
              f"WNS {t['wns']:+.3f} ns | WHS {t['whs']:+.3f} ns | "
              f"routing clean={run['routed']} | timing closed={run['closed']}")
