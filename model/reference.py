"""Golden image arithmetic. Uses floating weights and explicit floor, independent of RTL."""
import numpy as np


def _image(frame):
    a = np.asarray(frame)
    if a.ndim != 2 or not a.size or a.dtype != np.uint8:
        raise ValueError('expected a nonempty mono8 matrix')
    return a


def _q(x, size):
    if not 1 <= size <= 1024:
        raise ValueError('dimension cannot be encoded as signed Q5 coordinates')
    a = np.asarray(x, dtype=np.float64)
    if not np.all(np.isfinite(a)):
        raise ValueError('non-finite coordinate')
    return np.floor(np.clip(a, 0, size - 1) * 32).astype(np.uint32)


def encode_map(u, v, shape):
    """Broadcast pixel coordinates to a little-endian, row-major map for a resized H,W."""
    h, w = shape
    return np.asarray(_q(u, w) | (_q(v, h) << 16), dtype='<u4')


def decode_map(words):
    words = np.asarray(words, dtype='<u4')
    def signed(q):
        return (q.astype(np.uint16).view(np.int16)).astype(np.float64) / 32
    return signed(words), signed(words >> 16)


def sample(image, u, v):
    im = _image(image)
    h, w = im.shape
    def axis(z, n):
        q = np.floor(np.clip(z, 0, n-1)*32.0)/32.0
        i = q.astype(np.intp)
        return i, np.minimum(i+1, n-1), q-i
    x, X, a = axis(np.asarray(u, np.float64), w)
    y, Y, b = axis(np.asarray(v, np.float64), h)
    top = (1-a)*im[y, x] + a*im[y, X]
    bot = (1-a)*im[Y, x] + a*im[Y, X]
    return np.floor((1-b)*top + b*bot + .5).astype(np.uint8)


def resize(frame, shape):
    h, w = _image(frame).shape
    rh, rw = shape
    # Integer products precede division, exactly matching the origin convention.
    return sample(frame, (np.arange(rw)*w)/rw, (np.arange(rh)[:, None]*h)/rh)


def rectify(resized, words):
    return sample(resized, *decode_map(words))


def process(frame, shape, words):
    mid = resize(frame, shape)
    return mid, rectify(mid, words)
