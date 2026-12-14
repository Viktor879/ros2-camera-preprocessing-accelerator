"""Deterministic adversarial frames, synthetic calibration and golden DDR files."""
import argparse
from pathlib import Path
import numpy as np
from reference import encode_map, process


def lens(x, y, w, h):
    # Synthetic inverse distortion with one radial coefficient, normalized by the half diagonal.
    x0, y0 = (w - 1) / 2, (h - 1) / 2
    dx, dy = x - x0, y - y0
    k = 1 - .22 * ((dx*dx + dy*dy) / (x0*x0 + y0*y0))
    return x0 + dx*k, y0 + dy*k


def target(x, y, w, h):
    grid = np.where(((np.floor(x/64).astype(int) + np.floor(y/60).astype(int)) & 1) == 0, 205, 63)
    grid = np.where((x % 64 < 4) | (y % 60 < 4), 249, grid)
    rr = (x-w//2)**2 + (y-h//2)**2
    return np.where(rr < (h//4)**2, 32 + 200*((np.sqrt(rr)//14) % 2), grid).astype('u1')


def distorted_target(X, Y):
    """Render a camera with barrel distortion by inverting r_d=r*(1-0.22*r^2)."""
    # Optical center and radius use the input lattice (origin-aligned downscale).
    dx, dy = X-639.0, Y-359.0
    rd = np.hypot(dx,dy)/np.hypot(639.0,359.0)
    lo, hi = np.zeros_like(rd), np.ones_like(rd)
    for _ in range(28):
        r = (lo+hi)/2
        below = r*(1-.22*r*r) < rd
        lo = np.where(below,r,lo)
        hi = np.where(below,hi,r)
    scale = 1/(1-.22*r*r)
    x, y = 639.0+dx*scale, 359.0+dy*scale
    # Permit a small image margin to support interpolation at the outer boundary.
    mask = (rd<=.78) & (x>=-5) & (x<1285) & (y>=-5) & (y<725)
    return np.where(mask,target(x,y,1280,720),24).astype('u1')


def generate(root, count):
    rng = np.random.default_rng(4523)
    root.mkdir(parents=True, exist_ok=True)
    cases = []
    def emit(name, frame, size, words):
        h,w = frame.shape
        rh,rw = size
        oh,ow = words.shape
        assert w%4 == rw%4 == ow%4 == 0
        path = root/name
        path.mkdir(exist_ok=True)
        mid, out = process(frame, size, words)
        for f, data in [('input',frame), ('map',words.astype('<u4')),
                        ('resized',mid), ('output',out)]:
            data.tofile(path/(f+'.bin'))
        cases.append(f'{name} {w} {h} {rw} {rh} {ow} {oh}')

    def pixels(h,w):
        return rng.integers(0,256,(h,w),dtype='u1')
    def random_words(h,w,shape):
        rh,rw = shape
        return encode_map(rng.random((h,w))*rw, rng.random((h,w))*rh, shape)
    y,x = np.indices((12,20))
    Y,X = np.indices((24,40))
    ramp = ((13*X+29*Y) % 256).astype('u1')
    emit('ramp_identity', ramp, x.shape, encode_map(x,y,x.shape))
    # Uneven checker period prevents complete aliasing on the even lattice.
    checker = ((((X//3 + Y//3) & 1) * 255)).astype('u1')
    emit('checker_half', checker, x.shape, encode_map(x+.5,y+.5,x.shape))
    corners = np.zeros_like(ramp)
    corners[0,0], corners[0,-2], corners[-2,0], corners[-2,-2] = 1,71,143,255
    emit('corners', corners, x.shape, encode_map(19*(x%2),11*(y%2),x.shape))
    emit('bottom_right', corners, x.shape, encode_map(0*x+19,0*y+11,x.shape))
    # Supply raw out-of-range fields to exercise the defensive sign/clamp path.
    bad = np.array([[0xffff8000,0x7fff7fff,0x80007fff,0x7fff8000]],dtype='<u4')
    emit('signed_extremes', corners, x.shape, bad)
    emit('tiny_tie', np.array([[0,5,1,5,254,0,255,0]]*2,dtype='u1'),
         (1,4), encode_map([[.5,1.5,2.5,3.]],0,(1,4)))
    fy,fx = np.indices((32,32))
    emit('all_1024_phases', pixels(13,28),(6,12),
         encode_map(3+fx/32,1+fy/32,(6,12)))
    emit('noninteger',pixels(31,52),(19,36),random_words(17,28,(19,36)))
    emit('constant_white',np.full((13,28),255,'u1'),(11,24),random_words(9,28,(11,24)))
    emit('near_unity',pixels(360,640),(359,636),random_words(7,36,(359,636)))
    emit('large_stride',pixels(720,1280),(1,4),random_words(3,12,(1,4)))
    for i in range(count):
        rw = int(rng.integers(1,23))*4
        rh = int(rng.integers(1,73))
        ow = int(rng.integers(1,27))*4
        oh = int(rng.integers(1,83))
        w = rw+int(rng.integers(1,27))*4
        h = rh+int(rng.integers(1,69))
        emit('random_%02d'%i,pixels(h,w),(rh,rw),random_words(oh,ow,(rh,rw)))
    y,x = np.indices((360,640))
    Y,X = np.indices((720,1280))
    image = distorted_target(X,Y)
    target(2*x,2*y,1280,720).tofile(root/"ideal.bin")
    emit('full_lens',image,x.shape,encode_map(*lens(x,y,640,360),x.shape))
    emit('full_identity',image,x.shape,encode_map(x,y,x.shape))
    emit('full_shuffle',pixels(720,1280),x.shape,random_words(*x.shape,x.shape))
    (root/'manifest.txt').write_text('\n'.join(cases)+'\n')
    print(f'Vectors: {len(cases)} frames, NumPy {np.__version__}, seed 4523')


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=Path('build/vectors'))
    p.add_argument('--random',type=int,default=32)
    a=p.parse_args()
    generate(a.out,a.random)
