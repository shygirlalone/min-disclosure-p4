import unittest
import numpy as np
from traffic import make_frame,plan
from mazu import vector,Detector


class TestMazu(unittest.TestCase):
    def test_frame(self):
        pkt=make_frame(bytes(6),3,480)
        self.assertEqual(len(pkt),494)
        self.assertEqual(pkt[34:38],bytes.fromhex("9c4301bb"))

    def test_wrap(self):
        old=dict(num=2**32-1,octets=2**32-100)
        a=dict(num=1,octets=860,length=[480,480],ticks=[2**32-10,5])
        b=dict(a,ticks=[5,20])
        np.testing.assert_allclose(vector(old,a),vector(old,b))
        self.assertEqual(vector(old,a).shape,(30,))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            vector(dict(num=0,octets=0),dict(num=0,octets=0))
        with self.assertRaises(ValueError):
            vector(dict(num=0,octets=0),dict(num=1,octets=101,length=[100],ticks=[1]))

    def test_spectrum(self):
        old=dict(num=0,octets=0)
        x=[200,800]*8
        def vec(s):
            return vector(old,dict(num=16,octets=sum(s),length=s,ticks=list(range(16))))
        self.assertFalse(np.allclose(vec(x),vec(sorted(x))))
        np.testing.assert_allclose(vec(x)[:3],vec(sorted(x))[:3])

    def test_model(self):
        x=np.ones((10,30))
        model=Detector.fit(x,x)
        self.assertFalse(model.infer(x[0])[1])
        self.assertTrue(model.infer(x[0]*2)[1])
        self.assertIs(model.update(x,x)[0],model)
        new,rate=model.update(2*x,2*x)
        self.assertEqual(rate,1.)
        self.assertFalse(new.infer(2*x[0])[1])
        with self.assertRaises(ValueError):
            model.update([],x)

    def test_patterns(self):
        mixed=plan(813,'mixed',16)
        self.assertEqual(len(mixed),10)
        self.assertEqual(sum(v['pattern']!='normal' for v in mixed.values()),4)


if __name__=="__main__":
    unittest.main()
