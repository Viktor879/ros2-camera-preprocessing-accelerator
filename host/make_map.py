"""Generate an inverse map for a monocular pinhole camera with radial/tangential distortion."""
import argparse
import json
from pathlib import Path
import numpy as np
from model.reference import encode_map
from host.driver import dimensions


def calibration(cfg):
    source, resized, output = (cfg[key] for key in ('source_hw','resized_hw','output_hw'))
    dimensions(source, resized, output)
    ih, iw = source
    rh, rw = resized
    fx, fy, cx, cy = cfg['source_intrinsics']
    ax, ay, ox, oy = cfg['output_intrinsics']
    k1, k2, p1, p2, k3 = cfg['distortion']
    if min(fx, fy, ax, ay) <= 0:
        raise ValueError('focal lengths must be positive')
    j, i = np.indices(output)
    x, y = (i-ox)/ax, (j-oy)/ay
    r2 = x*x + y*y
    f = 1 + r2*(k1 + r2*(k2 + r2*k3))
    u = fx*(x*f + 2*p1*x*y + p2*(r2+2*x*x)) + cx
    v = fy*(y*f + p1*(r2+2*y*y) + 2*p2*x*y) + cy
    return encode_map(u*rw/iw, v*rh/ih, (rh, rw))


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('json',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    coords=calibration(json.loads(args.json.read_text()))
    args.output.parent.mkdir(exist_ok=True,parents=True)
    coords.tofile(args.output)
    print(f'Wrote {coords.shape} little-endian map, {coords.nbytes} bytes')
