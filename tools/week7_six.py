"""Offline six-view benchmark, control message payloads only."""
import csv,json,sys
from math import log2
from itertools import product
from pathlib import Path
from collections import Counter
from tools.week7_disclosure import profile,bits,ternary
from tools import md_policy as p
from proto.action_label import ActionLabel
from proto.constants import MSG_LABEL_REVOKE
from proto.timebase import ms_to_ticks

def run():
    hist=Counter()
    full=0
    for d,k,w in product(range(1,101),range(1,101),range(1,4)):
        private=dict(deadline_ms=d,remaining_bytes=k*10000,weight=w/3,capacity_bps=100000000,loss_ratio=0)
        b=json.dumps({'1':private},separators=(',',':')).encode()
        assert p.parse_snapshot(b)['1']==private
        full+=len(b)*8
        hist[profile(d,k,w)]+=1
    assert sum(hist.values())==30000
    # Context changes every 400 ms, exactly on a refresh boundary.
    pos=sum(n*sum(a>0 for a,c in seq) for seq,n in hist.items())/150000
    for seq in hist:
        for j,(a,code) in enumerate(seq):
            r=dict(queue_level=(2,4,6,10,15)[j],load_level=4,path_level=15)
            assert not a or p.covers(code,r)
            label=ActionLabel(flow_id=1,context_id=j+1,sequence=j+1,expiry=ms_to_ticks(50),
                function_id=2 if a else 0,priority=(0,3,6)[a],validity_id=code)
            if not a:label.msg_type=MSG_LABEL_REVOKE
            assert ActionLabel.decode(label.encode(),ranges=True)==label
    out=csv.writer(sys.stdout,lineterminator='\n')
    out.writerow(['packets','method','conditional_MI_bits','mean_payload_bits','mean_messages','scope'])
    for n in (1,200,400,600,800,1000):
        count=(n+199)//200
        a,b=(bits(hist,count,i) for i in (1,2))
        assert a<=b<=log2(30000)
        # All repeated labels inside a block are deterministic given its first label.
        for m,mi,size,num,scope in [
            ('min_disc',b,192,count if n==1 else count*(1+9*pos),'action+range'),
            ('Full-State',log2(30000),full/30000,1,'static compact JSON'),
            ('Periodic-Action',a,192,(n+4)//5,'10ms'),
            ('PLUS',a,184,n,'PCF action extension'),
            ('Sidekick',a,192,count,'added action channel'),
            ('Mazu',a,192,count,'added action channel')]:
            out.writerow([n,m,round(mi,6),round(size*num,3),round(num,6),scope])

if __name__=='__main__':run()
