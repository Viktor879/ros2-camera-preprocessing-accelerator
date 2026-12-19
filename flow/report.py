"""Check the regression artifacts before publishing a concise, readable evidence set."""
from pathlib import Path
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys

import numpy as np

from assessment import render_assessment, update_checksums, update_readme

b=Path('build')
dest=b/'evidence'


def require(condition, msg):
    if not condition:
        raise RuntimeError(msg)


def version(prog, flag):
    return subprocess.check_output([prog,flag],text=True).splitlines()[0]


def rtl(folder, label):
    out=dest/label
    out.mkdir(exist_ok=True,parents=True)
    rows=list(csv.DictReader((folder/'rtl.csv').open()))
    require(len(rows)==55, 'incomplete RTL regression')
    for r in rows:
        n={k:int(v) for k,v in r.items() if k not in ('case','profile','result')}
        require(r['result']=='PASS' and not n['mismatches'], 'mismatch')
        require(n['input_bytes']==n['iw']*n['ih'] and n['mid_bytes']==n['rw']*n['rh']
                and n['map_bytes']==4*n['ow']*n['oh'] and n['out_bytes']==n['ow']*n['oh'],
                'byte count')
        require(n['ar']==(n['input_bytes']+63)//64+(n['map_bytes']+63)//64 and
                n['aw']==(n['mid_bytes']+63)//64+(n['out_bytes']+63)//64,'burst count')
        require(max(n['mid_response'],n['last_input'])<n['first_map_request']<n['final_response']
                ==n['cycles']==n['setup']+n['resize']+n['rectify'],'barrier order')
    require((folder/'lens_rtl.bin').read_bytes()==(b/'vectors/full_lens/output.bin').read_bytes(),
            'captured frame')
    require((folder/'lens_mid.bin').read_bytes()==(b/'vectors/full_lens/resized.bin').read_bytes(),
            'captured intermediate')
    require('reported 0 problems' in (folder/'check.txt').read_text(),'structural check')
    require('PASS 55 RTL jobs' in (folder/'rtl.txt').read_text(),'missing RTL completion')
    for name in ['area.txt','check.txt','stat.json','rtl.csv','rtl.txt']:
        lines=(folder/name).read_text().splitlines()
        (out/name).write_text('\n'.join(line.rstrip() for line in lines).rstrip()+'\n')
    path=(folder/'sta.txt').read_text()
    # Keep all warnings about missing primitives plus the actual first path.
    # Preserve the top-level excerpt even when per-memory STA appears first.
    prefix=path.split('Warning: Endpoint')[0]
    top=prefix.rfind("Latest arrival time in 'camera_top'")
    if top >= 0:
        prefix=prefix[top:]
    prefix=prefix.split('Arrival histogram:')[0].rstrip()
    prefix="Partial top-level STA. Memory submodules and missing arcs limit this estimate.\n"+prefix
    note='\n\nFull output in the build directory. Unmodeled endpoint warnings: '+str(path.count('Warning: Endpoint'))
    (out/'path.txt').write_text(prefix+note+'\n')
    cells=json.loads((folder/'stat.json').read_text())['design']['num_cells_by_type']
    counts=[sum(cells.get('LUT'+str(i),0) for i in range(1,7)),
            sum(v for k,v in cells.items() if k.startswith('FD')),
            cells.get('DSP48E1',0),cells.get('RAMB18E1',0)+2*cells.get('RAMB36E1',0)]
    require(counts[3]>0,'no BRAM mapping')
    return rows,counts


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--save',action='store_true')
    opt=p.parse_args()
    dest.mkdir(parents=True,exist_ok=True)
    require((b/'bank.txt').read_text().strip() ==
            'PASS addresses=57600 reads=115240 hold_checks=86400 mismatches=0', 'bank regression')
    axes=(b/'axes.txt').read_text()
    require('pairs=38320 ' in axes and 'pairs=194220 ' in axes
            and axes.count('mismatches=0')==2, 'axis regression')
    native=(b/'native.txt').read_text()
    require('PASS frames=46 resized=981812 output=773288 mismatches=0' in native,'native regression')
    require((b/'unit.txt').read_text().rstrip().endswith('OK'),'Python tests')
    a,area=rtl(b,'split')
    c,small=rtl(b/'compact','compact')
    require([(r['case'],r['profile'],r['seed']) for r in a]==
            [(r['case'],r['profile'],r['seed']) for r in c],'paired experiments')
    for f in ['unit.txt','axes.txt','bank.txt','native.txt','resized.png','rectified.png','CAM1_Demo.html']:
        shutil.copyfile(b/f,dest/f)
    tools=[sys.version.splitlines()[0],'NumPy '+np.__version__,
           version(os.getenv('CXX','c++'),'--version'),
           version(os.getenv('VERILATOR') or shutil.which('verilator') or 'verilator-cli','--version'),
           version(os.getenv('YOSYS') or shutil.which('yosys') or 'yowasp-yosys','-V')]
    (dest/'tools.txt').write_text('\n'.join(tools)+'\n')
    for name in ('vivado', 'registered'):
        routed = Path('results') / name
        if (dest/name).is_dir():
            shutil.rmtree(dest/name)
        if routed.is_dir():
            shutil.copytree(routed, dest/name)
    metrics=json.loads((b/'optical.json').read_text())
    def total(k): return sum(int(r[k]) for r in a)
    periods=[int(r['start_period']) for r in a if int(r['start_period'])]
    require(len(periods)==2 and len(set(periods))==1,'repeated starts')
    def lens(rows, mode='clean'):
        return next(r for r in rows if r['case']=='full_lens' and r['profile']==mode)
    r=lens(a)
    sweep=[]
    for mode in ['clean','gaps','stress']:
        row=lens(a,mode)
        n=int(row['cycles'])
        cols=' | '.join(f"{int(row[k]):,}" for k in ['setup','resize','rectify','cycles','full_cycles'])
        sweep.append(f'| {mode} | {cols} | {n/1e5:.3f} | {1e8/n:.2f} | {n*30/1e6:.3f} |')
    synthesis=[]
    for label,rows,counts in [('split',a,area),('compact',c,small)]:
        synthesis.append(f'| [{label}]({label}/area.txt) | '+ ' | '.join(f'{x:,}' for x in counts)
                         +f" | {int(lens(rows)['cycles']):,} |")
    d=(metrics['resized']-metrics['rectified'])/metrics['resized']
    summary=f"""# RTL measurements and synthesis

The benchmark uses 1280 × 720 mono8 input, a 640 × 360 intermediate and 640 × 360 output. The split sampler is the default. The 100 MHz column converts counts using a target clock. The assessment below records the status of the routed clock separately from simulated cycle counts.

{render_assessment(dest)}

## Verification

- [Python and host](unit.txt) passed 10 tests. [Native C++](native.txt) passed 46 cases with both standalone passes and the integrated kernel.
- [Pixel bank](bank.txt) completed 115,240 synchronous reads and 86,400 retention checks with zero mismatches across all 57,600 addresses.
- [Axis tests](axes.txt) checked every table entry for 38,320 horizontal and 194,220 vertical dimension pairs against exact division.
- [Split RTL](split/rtl.csv) passed {len(a)} jobs, comparing {total('mid_bytes'):,} intermediate and {total('out_bytes'):,} output bytes with zero mismatches. That covers {total('ar'):,} read bursts and {total('aw'):,} write bursts. Two jobs intentionally inject response errors and check that the error flag is set.
- [Compact RTL](compact/rtl.csv) passed the same {len(c)} jobs. Both configurations check every transferred byte, burst address, response barrier and output count. The matching [split log](split/rtl.txt) and [compact log](compact/rtl.txt) record completion.
- Both plots below decode captured RTL writes. Against the synthetic, undistorted grid the mean absolute pixel error falls from {metrics['resized']:.2f} to {metrics['rectified']:.2f} gray levels ({d:.1%} reduction). This evaluates one known distortion model. The bit-exact verification above compares hardware with the quantized algorithm, a different question.

| Resized DDR image | Rectified DDR image |
|---|---|
| ![Resized test image](resized.png) | ![Corrected test image](rectified.png) |

## Latency and overlap

| Memory | Setup | Resize | Rectify | Total cycles | FIFO full cycles | ms at 100 MHz | fps at 100 MHz | MHz for 30 fps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(sweep)}

The time budget is 33.333 ms. The two consecutive start intervals in the clean run were {periods[0]:,} and {periods[1]:,} clocks, including the test driver's counter reads and restart. This corresponds to {1e8/periods[0]:.2f} frames/s at 100 MHz. The sweep uses reciprocal job latency. Real host overhead and DDR service can move either figure.

Read and write beats completed on the same edge in {int(r['rw_same_cycle_p1']):,} resize cycles and {int(r['rw_same_cycle_p2']):,} rectification cycles. The map path accepted {r['map_peak_run']} consecutive words at its peak. The first map request was accepted at cycle {int(r['first_map_request']):,}, after the last intermediate response at {int(r['mid_response']):,}. The last output response and kernel completion both occurred at cycle {int(r['final_response']):,}.

## Xilinx 7-series mapping

| Sampler | LUT1–6 | Flip-flops | DSP48E1 | 18 Kb RAM equivalents | Clean cycles |
|---|---:|---:|---:|---:|---:|
{chr(10).join(synthesis)}

The totals count primitives after synthesis without pads, including the preserved memory submodules. Distributed memories are listed separately in the raw reports. Both [split](split/check.txt) and [compact](compact/check.txt) structural checks passed. The [split path](split/path.txt) and [compact path](compact/path.txt) are partial timing diagnostics with missing arcs. Neither establishes timing closure. The Part C table uses Vivado implementation evidence when available.

[Tool versions](tools.txt) and the [test protocol](../plans/testbench.md) identify how to regenerate these measurements.
"""
    (dest/'summary.md').write_text(summary)
    update_checksums(dest)
    if opt.save:
        shutil.copytree(dest,'results',dirs_exist_ok=True)
        update_readme(Path('results'))
    print('Verified both RTL builds, native baseline, host tests, counts and reports.')
    print('Review',('results' if opt.save else 'build/evidence')+'/summary.md')


if __name__=='__main__':
    main()
