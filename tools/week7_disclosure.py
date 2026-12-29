"""Offline information views, run with python -m tools.week7_disclosure."""
from tools import md_policy as p
from collections import Counter
from itertools import product
from math import log2

def ternary(r,x):
    return p.decide(r,x)[2]//3

def profile(d,k,w):
    x=dict(deadline_ms=d,remaining_bytes=k*10000,weight=w/3,capacity_bps=100000000,loss_ratio=0)
    values=[]
    for q in (2,4,6,10,15):
        r=dict(queue_level=q,load_level=4,path_level=15)
        a=ternary(r,x)
        values.append((a,p.validity(r,x,ternary) if a else 0))
    return tuple(values)

def bits(groups,length,fields):
    result=0
    for i in range(5):
        hist=Counter()
        for sequence,n in groups.items():
            hist[tuple(v[:fields] for v in (sequence*2)[i:i+length])]+=n
        result+=sum(k/30000*log2(30000/k) for k in hist.values())
    return result/5

if __name__=='__main__':
    groups=Counter(profile(*x) for x in product(range(1,101),range(1,101),range(1,4)))
    assert sum(groups.values())==30000
    print('packets,full_state_bits,action_bits,action_range_bits,extra_range_bits')
    for n in (1,200,400,600,800,1000):
        a,b=(bits(groups,(n+199)//200,j) for j in (1,2))
        assert a<=b+1e-10
        print(n,*(round(v,6) for v in (log2(30000),a,b,b-a)),sep=',')
