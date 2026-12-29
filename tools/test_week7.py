from types import SimpleNamespace
from unittest.mock import patch
import unittest
from proto import ActionLabel, CtxReport, ProtoError
from proto.constants import MSG_LABEL_REVOKE
from tools import md_agent as agent, md_policy as policy
from tools.test_week4 import demand


class Week7(unittest.TestCase):
    def test_hardware_interval(self):
        for tag in range(4):
            for lo in range(32):
                for hi in range(32):
                    code = tag << 14 | lo << 9 | hi << 4 | 15
                    for total in range(31):
                        hw = (tag==1 and hi!=31 and not ((total-lo)&128)
                              and not ((hi-total)&128))
                        r = dict(queue_level=min(total,15),load_level=max(total-15,0),path_level=15)
                        self.assertEqual(hw,policy.covers(code,r))

    def test_load_transition(self):
        r = dict(queue_level=6,load_level=8,path_level=15)
        d = demand()
        code=policy.validity(r,d)
        for load in range(16):
            other=dict(r,load_level=load)
            if policy.covers(code,other):
                self.assertEqual(policy.decide(r,d),policy.decide(other,d))
        self.assertTrue(policy.covers(code,dict(r,queue_level=5,load_level=9)))

    def test_codec(self):
        wire = ActionLabel(validity_id=0x423f).encode()
        self.assertEqual(len(wire),24)
        self.assertEqual(ActionLabel.decode(wire,ranges=True).validity_id,0x423f)
        with self.assertRaises(ProtoError):
            ActionLabel.decode(wire)
        with self.assertRaises(ProtoError):
            ActionLabel.decode(wire[:-1]+bytes([wire[-1]^1]),ranges=True)

    def test_ranges(self):
        for q in range(16):
            for l in range(16):
                for p in range(16):
                    r = dict(queue_level=q,load_level=l,path_level=p)
                    d = demand()
                    code = policy.validity(r,d)
                    self.assertTrue(policy.covers(code,r))
                    self.assertFalse(policy.covers(code,dict(r,path_level=p^1)))
                    other = dict(r,load_level=l^1)
                    self.assertEqual(policy.covers(code,other),policy.decide(r,d)==policy.decide(other,d))
                    for j in range(16):
                        other = dict(r,queue_level=j)
                        self.assertEqual(policy.covers(code,other),
                                         policy.decide(r,d)==policy.decide(other,d))

    def simulate(self,events,period=0,full=False):
        sent=[]
        clock=[0]
        state=[{'1':demand()}]
        frames=[]
        events=iter(events)
        def poll(*args):
            step=next(events,None)
            if step is None:
                raise EOFError
            clock[0], event=step
            if isinstance(event,dict):
                state[0]=event
                return [],[],[]
            version,q=event
            frames.append(bytes(12)+bytes.fromhex('5555')+CtxReport(
                flow_id=1,context_id=version,queue_level=q,path_level=0).encode())
            return [sock],[],[]
        sock=SimpleNamespace(send=sent.append,recvfrom=lambda n:(frames.pop(),None))
        args=SimpleNamespace(demand='x',no_revoke=False,verbose=False,max_labels=0,
                             selective=not period and not full,full_state=full,
                             periodic_ms=period,poll_ms=10,expiry_ms=100)
        grant={'flows':{'1':[[2,0,i,0] for i in range(1,8)]}}
        with patch.object(agent.time,'monotonic',side_effect=lambda: clock[0]),patch.object(
                agent.select,'select',side_effect=poll),patch.object(
                agent.Path,'read_bytes',side_effect=lambda:__import__('json').dumps(state[0]).encode()),self.assertRaises(EOFError):
            agent.run(sock,bytes(6),grant,state[0],args)
        return [ActionLabel.decode(f[14:],verify_crc=False,ranges=True) for f in sent]

    def test_reuse_and_stale(self):
        tags=self.simulate([(0,(1,0)),(.001,(2,1)),(.002,(1,15)),(.003,(3,15))])
        self.assertEqual([t.context_id for t in tags],[1,3])

    def test_private(self):
        tags=self.simulate([(0,(1,0)),(.015,{'1':demand(150000)}),
                            (.03,{'1':demand(60000)}),(.045,{})])
        self.assertEqual([t.sequence for t in tags],[1,2,3,4])
        self.assertEqual(tags[0].priority,tags[1].priority)
        self.assertNotEqual(tags[0].validity_id,tags[1].validity_id)
        self.assertNotEqual(tags[1].priority,tags[2].priority)
        self.assertEqual(tags[3].msg_type,MSG_LABEL_REVOKE)

    def test_refresh(self):
        tags=self.simulate([(0,(1,0)),(.05,{'1':demand()}),(.095,{'1':demand()})])
        self.assertEqual([t.sequence for t in tags],[1,2])

    def test_finished(self):
        for key in ('remaining_bytes','deadline_ms'):
            ended=demand()
            ended[key]=0
            tags=self.simulate([(0,(1,0)),(.015,{'1':ended})])
            self.assertEqual(tags[-1].msg_type,MSG_LABEL_REVOKE)

    def test_timer(self):
        tags=self.simulate([(0,(1,0)),(.005,(2,15)),(.011,{'1':demand()}),
                            (.021,{'1':demand()})],10)
        self.assertEqual([(t.context_id,t.sequence) for t in tags],[(2,1),(2,2)])

    def test_full(self):
        events=[(0,(1,0)),(.001,(2,1)),(.015,{'1':demand(60000)})]
        tags=self.simulate(events,full=True)
        self.assertEqual([t.priority for t in tags],[3,3,1])
        self.assertEqual([t.validity_id for t in tags],[0,0,0])

    def test_old_and_new_ranges(self):
        d = demand()
        r = dict(queue_level=6,load_level=8,path_level=15)
        later = dict(r,queue_level=5,load_level=9)
        old = policy.queue_only_validity(r,d)
        self.assertFalse(policy.queue_only_covers(old,later))
        self.assertTrue(policy.covers(policy.validity(r,d),later))

    def test_private_cache_hit(self):
        with patch.object(policy,"validity",wraps=policy.validity) as compute:
            sent = self.simulate([(0,(1,0)),(.001,(2,1)),(.02,{'1':demand()}),
                                  (.04,{'1':demand()}),(.095,{'1':demand()})])
        self.assertEqual(len(sent),2)
        self.assertEqual(compute.call_count,1)

    def test_backup_path_change(self):
        r = dict(queue_level=6,load_level=8,path_level=14)
        d = dict(demand(),backup_port=172)
        code = policy.validity(r,d)
        self.assertTrue(policy.covers(code,dict(r,queue_level=15,load_level=15)))
        self.assertFalse(policy.covers(code,dict(r,path_level=15)))
