"""Host boundary for CAM1. Shapes use (height, width) throughout Python."""
from time import monotonic
import numpy as np
from model.reference import process


def unpack_mono8(message):
    """Copy active bytes only. The publisher keeps the original header."""
    w, h, step = message.width, message.height, message.step
    if message.encoding != 'mono8' or w < 1 or h < 1 or step < w:
        raise ValueError('expected mono8 with a valid row stride')
    raw = np.frombuffer(message.data, dtype=np.uint8)
    if raw.size != step*h:
        raise ValueError('image payload length must equal height times step')
    return raw.reshape(h, step)[:, :w].copy()


def fill_message(dst, src, image):
    if image.ndim != 2 or image.dtype != np.uint8:
        raise ValueError('expected a mono8 output')
    dst.header = src.header
    dst.height, dst.width = image.shape
    dst.encoding = 'mono8'
    dst.step = dst.width
    dst.is_bigendian = 0
    dst.data = image.tobytes(order='C')
    return dst


def dimensions(source, resized, output):
    h, w = source
    rh, rw = resized
    oh, ow = output
    if not (1 <= rh <= 360 and rh < h <= 720 and
            4 <= rw <= 640 and rw < w <= 1280 and
            4 <= ow <= 640 and 1 <= oh <= 360 and (w | rw | ow) % 4 == 0):
        raise ValueError('unsupported CAM1 geometry')
    return [(y << 16) | x for y, x in (source, resized, output)]


def check_buffers(buffers):
    ranges = sorted((int(b.device_address), int(b.device_address)+b.nbytes) for b in buffers)
    if any(a < 0 or a % 64 or end > 2**32 for a, end in ranges):
        raise ValueError('expected aligned, 32-bit DMA addresses')
    if any(left[1] > right[0] for left, right in zip(ranges, ranges[1:])):
        raise ValueError('overlapping frame buffers')


class Camera:
    """Single-owner, synchronous host. Without MMIO it runs the golden model."""
    def __init__(self, source, resized, words, mmio=None, allocate=None):
        self.source, self.resized = source, resized
        self.map = np.array(words, dtype='<u4', order='C', copy=True)
        self.sizes = dimensions(source, resized, self.map.shape)
        self.mmio = mmio
        self.in_flight = False
        self.last_cycles = None
        if mmio is None:
            return
        if mmio.read(4) != 0x43414d31:
            raise RuntimeError('expected a CAM1 RTL instance')
        self.src = allocate(shape=source, dtype='u1')
        self.mid = allocate(shape=resized, dtype='u1')
        self.coords = allocate(shape=self.map.shape, dtype='<u4')
        self.out = allocate(shape=self.map.shape, dtype='u1')
        self.buffers = [self.src, self.mid, self.coords, self.out]
        check_buffers(self.buffers)
        self.coords[:] = self.map
        self.coords.sync_to_device()
        # Avoid dirty CPU lines being evicted over subsequent accelerator writes.
        self.mid.sync_to_device()
        self.out.sync_to_device()

    def run(self, frame, timeout=1.0):
        if frame.shape != self.source or frame.dtype != np.uint8:
            raise ValueError('frame dimensions or type differ from the configured input')
        if self.mmio is None:
            return process(frame, self.resized, self.map)[1]
        io = self.mmio
        if self.in_flight or not io.read(0) & 1:
            raise RuntimeError('device busy or previous transfer still outstanding')
        self.last_cycles = None
        self.src[:] = frame
        self.src.sync_to_device()
        values = [int(b.device_address) for b in self.buffers] + self.sizes
        for index, value in enumerate(values):
            io.write(0x10 + 4*index, value)
        self.in_flight = True
        io.write(0, 1)
        deadline = monotonic() + timeout
        while True:
            status = io.read(0)
            if status & 2:
                break
            if monotonic() >= deadline:
                raise TimeoutError('DMA is outstanding. Keep buffers allocated until reset or completion.')
        self.in_flight = False
        if status & 4 or not status & 1:
            raise RuntimeError('CAM1 configuration or memory error')
        if io.read(0x3c) != self.mid.size or io.read(0x40) != self.out.size:
            raise RuntimeError('unexpected pixel count')
        self.last_cycles = io.read(0x30)
        self.out.sync_from_device()
        return np.array(self.out, copy=True)

    def intermediate(self):
        if self.mmio is None or self.in_flight or self.last_cycles is None:
            raise RuntimeError('no completed hardware image')
        self.mid.sync_from_device()
        return np.array(self.mid, copy=True)
