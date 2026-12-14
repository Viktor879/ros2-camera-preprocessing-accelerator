import unittest
from fractions import Fraction
import math
import numpy as np
from model.reference import encode_map, decode_map, sample, resize, rectify


class Golden(unittest.TestCase):
    def test_round_only_once(self):
        a=np.array([[0,1],[0,0]],'u1')
        self.assertEqual(sample(a,.5,.5),0)  # rounding either row early would give 1
        self.assertEqual(sample(a,.5,0),1)
        self.assertEqual(sample(a,.49999,0),0)
        self.assertEqual(sample(255-a,.5,0),255)

    def test_field_order(self):
        self.assertEqual(encode_map(1.53125,2.25,(8,8)).item(),0x00480031)
        self.assertEqual(encode_map(-5,10,(3,3)).item(),0x00400000)
        self.assertEqual(encode_map(1000,800,(360,640)).item(),(359*32<<16)+639*32)
        self.assertEqual(decode_map(np.uint32(0xffe0fff0)),(-.5,-1))
        with self.assertRaises(ValueError):
            encode_map(np.nan,0,(3,3))

    def test_clamp(self):
        a=np.array([[5,7],[12,19]],'u1')
        self.assertEqual(rectify(a,0x7fff8000).item(),12)
        self.assertEqual(rectify(a,0x80007fff).item(),7)
        self.assertEqual(rectify(a,0xffffffff).item(),5)
        self.assertEqual(rectify(a,0x7fff7fff).item(),19)

    def test_origins(self):
        a=np.arange(80,dtype='u1').reshape(8,10)
        np.testing.assert_array_equal(resize(a,(4,5)),a[::2,::2])
        b=resize(a,(3,7))
        for y,x in np.ndindex(b.shape):
            u=Fraction((x*10*32)//7,32)
            v=Fraction((y*8*32)//3,32)
            self.assertEqual(b[y,x],math.floor(u+10*v+Fraction(1,2)))

    def test_phases(self):
        y,x=np.indices((32,32))
        p=np.array([[1,249],[201,67]],'u1')
        expected=(1*(32-x)*(32-y)+249*x*(32-y)+201*(32-x)*y+67*x*y+512)//1024
        np.testing.assert_array_equal(sample(p,x/32,y/32),expected)

if __name__ == '__main__':
    unittest.main()
