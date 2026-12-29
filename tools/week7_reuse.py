"""Experiment 3: deterministic per-flow replay, no sockets or hardware."""
import csv
import sys
from collections import Counter
from random import Random
from tools import md_policy as policy

REPORTS = [dict(queue_level=6,load_level=l,path_level=15) for l in (8,9)]


def replay(state, ttl):
    actions = [policy.decide(r,state) for r in REPORTS]
    ranges = [policy.validity(r,state) for r in REPORTS]
    counts = Counter()
    for mode in ("periodic","exact","queue_only","selective"):
        installed = None
        last = -ttl
        code = 0
        for ms in range(0,10000,10):
            i = ms//100%2
            change = ms%100 == 0
            renew = ms-last >= ttl-10
            if mode=="periodic" or (renew and actions[i][2]>0) or (change and
                    (mode!="selective" or not policy.covers(code,REPORTS[i]))):
                installed,code,last = actions[i],ranges[i],ms
                if not installed[2]:
                    code = 0
                    counts[mode+"_revoke"] += 1
                counts[mode]+=1
            if installed != actions[i]:
                counts["errors"]+=1
    counts["changed"]=int(actions[0]!=actions[1])
    return counts


def main():
    rng=Random(7)
    states=[dict(remaining_bytes=rng.randint(10,100)*10000,deadline_ms=rng.randint(10,100),
                 weight=rng.choice([1/3,2/3,1]),loss_ratio=0,capacity_bps=10000000)
            for _ in range(1000)]
    out=csv.writer(sys.stdout,lineterminator="\n")
    out.writerow(["capacity_mbps","ttl_ms","flows","periodic","exact","queue_only","selective","changed_flows","errors","periodic_revoke","exact_revoke","selective_revoke"])
    for capacity,ttl in ((10,50),(10,1000),(100,50),(100,1000)):
        total=Counter()
        for i,x in enumerate(states,1):
            total.update(replay(dict(x,capacity_bps=capacity*1000000),ttl))
            if i in (100,200,400,600,800,1000):
                assert total["errors"]==0 and total["periodic"]==1000*i
                assert total["exact"]==total["queue_only"]
                out.writerow([capacity,ttl,i]+[total[k] for k in ("periodic","exact","queue_only","selective","changed","errors","periodic_revoke","exact_revoke","selective_revoke")])


if __name__=="__main__":
    main()

