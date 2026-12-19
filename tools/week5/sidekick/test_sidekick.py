import itertools
import unittest
from pathlib import Path
import sidekick as sk


class Tests(unittest.TestCase):
    def test_exhaustive(self):
        lib = Path(__file__).parent/"rust_build/libsk.so"
        rust = sk.Rust() if lib.exists() else None
        for k in range(3):
            for loss in itertools.combinations(range(1,33),k):
                sk.experiment(1,1,32,loss,True,rust=rust)

    def test_delta(self):
        self.assertEqual(sk.delta((0xffffffff,0xffffffff,0xffffffff,1),(0,1,3,2)),(1,2,4,2))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            sk.decode([1,2],(1,2,9,2))
        with self.assertRaises(ValueError):
            sk.experiment(1,1,257,[])

    def test_threshold(self):
        self.assertIsNone(sk.experiment(1,1,5,[2,3,5])["lost"])
        self.assertEqual(sk.experiment(10,1,256,[1,256],True)["lost"],[1,256])

    def test_packet(self):
        p = sk.frame(sk.HDR.pack(0x534b,1,2,0,5,*sk.ZERO)+bytes(62),bytes(6))
        self.assertEqual((len(p),p[42:50]),(128,bytes.fromhex("534b010200000005")))
