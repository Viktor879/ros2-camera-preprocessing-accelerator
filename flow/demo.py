"""Publish exact simulator byte arrays as lossless grayscale plots and an offline viewer."""
import base64
import csv
import json
import struct
import zlib
from pathlib import Path
import numpy as np

B=Path('build')


def grayscale(data):
    def chunk(tag, stream):
        return (struct.pack('>I',len(stream)) + tag + stream
                + struct.pack('>I',zlib.crc32(tag+stream)))
    header=struct.pack('>2I5B',640,360,8,0,0,0,0)
    pixels=b''.join(b'\0'+line.tobytes() for line in data)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)
            +chunk(b'IDAT',zlib.compress(pixels,9))+chunk(b'IEND',b''))


def render():
    html=Path('flow/viewer.html').read_text()
    target=np.fromfile(B/'vectors/ideal.bin','u1').reshape(360,640)
    metrics={}
    for name, capture, reference in [('resized','lens_mid','resized'),('rectified','lens_rtl','output')]:
        raw=(B/(capture+'.bin')).read_bytes()
        if raw!=(B/'vectors/full_lens'/(reference+'.bin')).read_bytes():
            raise RuntimeError('captured bytes differ from reference')
        data=np.frombuffer(raw,'u1').reshape(360,640)
        png=grayscale(data)
        (B/(name+'.png')).write_bytes(png)
        metrics[name]=float(np.mean(np.abs(data.astype(float)-target)))
        html=html.replace('@@'+name+'@@',base64.b64encode(png).decode())
    (B/'optical.json').write_text(json.dumps(metrics,indent=2)+'\n')
    rows={}
    with (B/'rtl.csv').open() as f:
        for r in csv.DictReader(f):
            if r['case']=='full_lens':
                rows[r['profile']]=[int(r[k]) for k in ('setup','resize','rectify','cycles','full_cycles')]
    html=html.replace('@@rows@@',json.dumps(rows))
    if '@@' in html or set(rows)!=set(['clean','gaps','stress']):
        raise RuntimeError('incomplete demo inputs')
    (B/'CAM1_Demo.html').write_text(html)
    print('Offline viewer written to build/CAM1_Demo.html')


if __name__=='__main__':
    render()
