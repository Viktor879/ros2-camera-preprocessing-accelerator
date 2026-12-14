import unittest
import numpy as np
from types import SimpleNamespace
from host.driver import Camera, check_buffers, dimensions, fill_message, unpack_mono8
from host.make_map import calibration
from model.reference import encode_map, process


class Buffer(np.ndarray):
    def sync_to_device(self):
        self.flushed = True

    def sync_from_device(self):
        self.invalidated = True


class Fake:
    """Exercise driver sequencing only. Numerical hardware is tested separately in RTL."""
    def __init__(self, mode='normal'):
        self.mode = mode
        self.reg = {0:1,4:0x43414d31}
        self.arrays = []

    def alloc(self,shape,dtype):
        a = np.empty(shape,dtype).view(Buffer)
        a.device_address = 0x100000*(1+len(self.arrays))
        self.arrays.append(a)
        return a

    def write(self,k,v):
        self.reg[k] = v
        if k==0:
            self.reg[0] = 0
            if self.mode=='hang':
                return
            x,m,coords,z = self.arrays
            assert x.flushed and coords.flushed
            assert [self.reg[0x10+4*i] for i in range(4)]==[b.device_address for b in self.arrays]
            assert [self.reg[0x20+4*i] for i in range(3)]==[0x00040008,0x00020004,0x00020004]
            m[:],z[:] = process(x,m.shape,coords)
            self.reg.update({0:7 if self.mode=='error' else 3,0x30:99,0x3c:m.size,
                             0x40:z.size-int(self.mode=='short')})

    def read(self,k):
        return self.reg[k]


class Host(unittest.TestCase):
    def setUp(self):
        self.frame=np.arange(32,dtype='u1').reshape(4,8)
        self.words=encode_map(np.arange(4),np.arange(2)[:,None],(2,4))

    def test_padded_rows_and_stamp(self):
        msg=SimpleNamespace(width=8,height=4,step=10,encoding='mono8',
                            data=np.pad(self.frame,((0,0),(0,2)),constant_values=99).tobytes(),
                            header=SimpleNamespace(stamp=1234567,frame_id='left'))
        image=unpack_mono8(msg)
        np.testing.assert_array_equal(image,self.frame)
        out=Camera((4,8),(2,4),self.words).run(image)
        dst=fill_message(SimpleNamespace(),msg,out)
        self.assertIs(dst.header,msg.header)
        self.assertEqual(dst.step,4)
        np.testing.assert_array_equal(unpack_mono8(dst),image[::2,::2])
        msg.encoding='rgb8'
        with self.assertRaises(ValueError):
            unpack_mono8(msg)
        msg.encoding='mono8'
        msg.step=12
        with self.assertRaises(ValueError):
            unpack_mono8(msg)

    def test_map(self):
        config=dict(source_hw=[4,8],resized_hw=[2,4],output_hw=[2,4],
                    source_intrinsics=[8.,8.,3.,1.],output_intrinsics=[4.,4.,1.5,.5],
                    distortion=[0,0,0,0,0])
        np.testing.assert_array_equal(calibration(config),self.words)

    def test_mmio(self):
        io=Fake()
        dev=Camera((4,8),(2,4),self.words,io,io.alloc)
        np.testing.assert_array_equal(dev.run(self.frame),self.frame[::2,::2])
        np.testing.assert_array_equal(dev.intermediate(),self.frame[::2,::2])
        self.assertTrue(dev.out.invalidated and dev.mid.invalidated)
        self.assertEqual(dev.last_cycles,99)

    def test_refuse_bad_buffers(self):
        for base in (0,1,2**32):
            with self.assertRaises(ValueError):
                check_buffers([SimpleNamespace(device_address=a,nbytes=64) for a in (0,base)])
        for dimensions_out in ((1,3),(1,644),(0,4)):
            with self.assertRaises(ValueError):
                dimensions((4,8),(2,4),dimensions_out)

    def test_fault_handling(self):
        for mode in ('error','short','hang'):
            io=Fake(mode)
            dev=Camera((4,8),(2,4),self.words,io,io.alloc)
            with self.assertRaises(TimeoutError if mode=='hang' else RuntimeError):
                dev.run(self.frame,timeout=0)
            if mode=='hang':
                with self.assertRaises(RuntimeError):
                    dev.run(self.frame)
