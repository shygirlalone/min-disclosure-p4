import unittest
import struct
from pathlib import Path
import re
import wire
from offline import Packet,trace,simulate,recovery,SHAPES,METHODS,LOW,TRIGGER,BPS,WARM


class Wire(unittest.TestCase):
    def test_layout(self):
        self.assertEqual(wire.PROBE.size,40)
        self.assertEqual(wire.LABEL.size,24)
        for method in METHODS:
            pkt=wire.packet(method,10,0,300,51,480,3 if method=="PLUS" else 0)
            self.assertEqual(len(pkt),494)
            self.assertEqual(sum(struct.unpack("!10H",pkt[14:34]))%65535,0)
            decoded=wire.parse(pkt)
            self.assertEqual((decoded.method,decoded.flow,decoded.ident),(method,10,51))

    def test_wrap(self):
        data=bytearray(wire.packet('min_disc',1,1,7,4,480))
        struct.pack_into('!4IBB',data,50,0xffff0000,0x90000,6,17,3,3)
        r=wire.parse(data)
        self.assertEqual(r.residence_ns,655360)
        self.assertEqual((r.delta18,r.depth,r.queue,r.requested),(17,6,3,3))

    def test_invalid(self):
        with self.assertRaises(ValueError):wire.label(1,1,0)
        with self.assertRaises(ValueError):wire.packet('PLUS',11,1,3,4,480)
        with self.assertRaises(ValueError):wire.parse(bytes(494))

    def test_label_p4_table(self):
        src=Path(__file__).with_name("case2.p4").read_text()
        pattern=r'\((0x44\d\d), 0x11, 2, (\d+), (\d+)\): bind_slot\((\d+), (\d+)\)'
        entries=re.findall(pattern,src)
        self.assertEqual(len(entries),40)
        for m in [True,False]:
            for f in range(1,11):
                for q in (0,3):
                    b=wire.label(f,q,19,m)
                    et=hex(int.from_bytes(b[12:14],'big'))
                    fields=wire.LABEL.unpack_from(b,14)
                    self.assertEqual((fields[0],fields[4],fields[5],fields[8]),(17,f,2,q))
                    self.assertIn((et,str(f),str(q),str(16*m+f),str(q)),entries)

    def test_recovery_waits_for_backlog(self):
        packets=[Packet(1,i,i+1,480,i,i,start=i,finish=50+i) for i in range(6)]
        packets[0].finish=1000
        self.assertIsNone(recovery(packets[:5],1,0))
        self.assertEqual(recovery(packets,1,0),1000)
        packets[2].start=LOW+3
        self.assertIsNone(recovery(packets,1,0))


class Scheduling(unittest.TestCase):
    def test_equivalent_actions(self):
        for shape in SHAPES:
            a,u=simulate(1,shape,'min_disc')
            b,v=simulate(1,shape,'PLUS')
            self.assertEqual(u,v)
            self.assertEqual(a["confirmed_us"],b["confirmed_us"])

    def test_invariants(self):
        for shape in SHAPES:
            events,target=trace(4,shape)
            self.assertEqual(sum(x.flow==target for x in events[WARM:]),
                             100 if shape.startswith('skew') else 20)
            triggers=[]
            for method in METHODS:
                r,packets=simulate(4,shape,method)
                triggers.append(r['trigger_ns'])
                self.assertIsNotNone(triggers[-1])
                self.assertEqual([p.offered for p in events],[p.offered for p in packets])
                self.assertEqual([p.size for p in events],[p.size for p in packets])
                ordered=sorted(packets,key=lambda p:p.start)
                for i,p in enumerate(ordered):
                    self.assertGreaterEqual(p.start,p.arrive)
                    if i:self.assertGreaterEqual(p.start,ordered[i-1].finish)
                    if p.qid==3:
                        self.assertEqual(p.flow,r['selected'])
                        self.assertGreater(p.arrive,r['trigger_ns'])
                    if p.arrive!=p.offered:
                        self.assertEqual((method,p.flow),('Sidekick',target))
                    self.assertEqual(p.finish-p.start,(p.size+38)*8*10**9//BPS)
                self.assertTrue(any(p.finish==triggers[-1] and p.flow==target
                                    and p.wait>=TRIGGER for p in ordered))
            self.assertEqual(len(set(triggers)),1)


if __name__=="__main__":unittest.main()
