import struct
import unittest
import plus
import read_hw


class Profile(unittest.TestCase):
    def test_wire(self):
        for cat in range(1, 11):
            for priority in [None] + list(range(8)):
                raw = plus.encode(cat, 0xffffffff, 7, priority, b"abc")
                expect = struct.pack("!IQII", 0xd8007ff0 + int(priority is not None),
                                     cat, 0xffffffff, 7)
                if priority is not None:
                    expect += bytes([0x42, 7, priority])
                self.assertEqual(raw, expect+b"abc")
                p = plus.decode(raw)
                self.assertEqual(plus.queue(p), priority or 0)
                self.assertEqual(p.payload, b"abc")

    def test_malformed(self):
        raw = plus.encode(1, 1, priority=3)
        for bad in [raw[:n] for n in range(23)] + [
                bytes(23), raw[:20]+b"\xff", raw[:20]+b"\x41\x07\x01",
                raw[:21]+b"\x04\x01", raw[:22]+b"\x08", raw[:12]+bytes(4)+raw[16:]]:
            with self.assertRaises(ValueError):
                plus.decode(bad)
        for args in [(11, 1), (1, 0), (1, 1, 0, 8)]:
            with self.assertRaises(ValueError):
                plus.encode(*args)

    def test_pairing(self):
        observe = plus.Observer().observe
        observe(plus.encode(1, 1), 0)
        observe(plus.encode(1, 2), 5)
        for cat, pse in [(1, 1), (2, 2)]:
            self.assertIsNone(observe(plus.encode(cat, 3, pse), 8)["rtt_ns"])
        reply = plus.encode(1, 3, 2)
        self.assertEqual(observe(reply, 10)["rtt_ns"], 5)
        self.assertIsNone(observe(reply, 11)["rtt_ns"])

    def test_frame(self):
        raw = plus.encode(1, 1, priority=7)
        f = plus.frame(raw, bytes(6))
        self.assertEqual(len(f), 65)
        self.assertEqual(sum(struct.unpack("!10H", f[14:34])) % 65535, 0)
        self.assertEqual(struct.unpack("!HHH", f[36:42]), (44444, 31, 0))
        self.assertEqual(f[42:], raw)

    def test_snapshot(self):
        def read(table, index, counter):
            if counter:
                return [2 if index == 1 else 0]
            return [0, dict(psn=1, pse=1, sent=0xfffffffe, echo=2)[table.split("_")[-1]]]
        result = read_hw.snapshot(read)
        self.assertEqual(result["queues"], {1: 2})
        self.assertEqual(result["cats"][0]["pipes"][1]["pair_gap_ticks"], 4)


if __name__ == "__main__":
    unittest.main()
