"""Deterministic non-preemptive output queue replay. Does not contact a device."""
import argparse
import csv
import gzip
import json
import random
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

from mazu import Detector, vector
from md_policy import evaluate
from sidekick import encode as quack, decode as missing
from wire import METHODS

HERE=Path(__file__).resolve().parent
MODEL=Detector(**json.loads((HERE/"model.json").read_text()))
SHAPES=("uniform_stable","uniform_burst","skew_stable","skew_burst")
BPS=20_000_000
TRIGGER=1_000_000
LOW=400_000
NEED=5
WARM=200
OBSERVE=50_000_000
DEMAND=dict(remaining_bytes=16000,deadline_ms=10,weight=1,loss_ratio=0,capacity_bps=BPS)


@dataclass
class Packet:
    flow:int
    serial:int
    ident:int
    size:int
    offered:int
    arrive:int
    qid:int=0
    start:int=0
    finish:int=0

    @property
    def wait(self):
        return self.start-self.arrive


def trace(seed,shape):
    """Ten round-robin warm-up streams and ten contending streams, time in ns."""
    rng=random.Random(7200+seed)
    target=seed%10+1
    ids=[0]*11
    out=[]
    def add(f,t):
        ids[f]+=1
        out.append(Packet(f,len(out),ids[f],480+rng.randint(-38,38),t,t))
    for j in range(WARM):
        add(j%10+1,j*320000)
    flows=[]
    for offset,count in enumerate(([100,60]+[5]*8) if shape.startswith("skew") else [20]*10):
        flows += [(target-1+offset)%10+1]*count
    rng.shuffle(flows)
    for j,f in enumerate(flows):
        t=(j//20)*3400000+(j%20)*2000 if shape.endswith("burst") else j*170000
        add(f,WARM*320000+t)
    return out,target


def mazu_decision(delivered):
    scores={}
    for f in range(1,11):
        recent=[p for p in delivered if p.flow==f][-16:]
        if len(recent)<16:continue
        data=dict(num=16,octets=sum(p.size for p in recent),
                  length=[p.size for p in recent],ticks=[p.arrive//1024 for p in recent])
        scores[f]=MODEL.score(vector(dict(num=0,octets=0),data))
    if not scores:return 0
    best=max(scores,key=scores.get)
    return best if scores[best]>MODEL.threshold else 0


def decision(method,target,delivered):
    if method=="FIFO":return 0
    if method=="Mazu":return mazu_decision(delivered)
    if method=="Sidekick":
        # No-loss trace: validate the cumulative feedback, then apply lab pacing.
        # P4 returns the pre-increment sums. Restore the current packet
        # before comparing with the sender's log up to that packet.
        current=delivered[-1]
        n,a,b=current.prior
        x=current.ident
        feedback=(n+1,a+x,b+x*x,x)
        if missing(list(range(1,x+1)),feedback)!=[]:
            raise ValueError("unexpected missing ID")
        return 0
    report=dict(queue_level=15,load_level=15,path_level=15)
    priority=evaluate(report,DEMAND)["level"]
    if priority!=3:raise ValueError("lab demand must select queue 3")
    return target


def recovery(packets,target,t0):
    """Finish of 5th qualifying packet, in original sequence and past old backlog."""
    if t0 is None:return None
    relevant=sorted((p for p in packets if p.flow==target),key=lambda p:p.serial)
    ready=t0
    streak=0
    for p in relevant:
        ready=max(ready,p.finish)
        if p.arrive<=t0:continue
        streak=streak+1 if p.wait<=LOW else 0
        if streak>=NEED:
            return ready-t0 if ready-t0<=OBSERVE else None
    return None


def simulate(seed,shape,method):
    packets,target=trace(seed,shape)
    future=deque(packets)
    queues={0:deque(),3:deque()}
    delivered=[]
    t=0
    t0=None
    chosen=0
    seen={i:[] for i in range(1,11)}
    while future or queues[0] or queues[3]:
        if not queues[0] and not queues[3]:
            t=max(t,future[0].arrive)
        while future and future[0].arrive<=t:
            p=future.popleft()
            if method=="Sidekick":
                p.prior=quack(seen[p.flow])[:3]
                seen[p.flow].append(p.ident)
            if t0 is not None and p.arrive>t0 and p.flow==chosen:
                p.qid=3
            queues[p.qid].append(p)
        current=(queues[3] or queues[0]).popleft()
        current.start=t
        # IP bytes + Ethernet header + FCS + preamble + IFG
        t+=((current.size+38)*8*10**9+BPS-1)//BPS
        current.finish=t
        delivered.append(current)
        if t0 is None and current.flow==target and current.wait>=TRIGGER:
            t0=t
            chosen=decision(method,target,delivered)
            if method=="Sidekick":
                for item in future:
                    if item.flow==target and item.offered>t0:
                        item.arrive=t0+2*(item.offered-t0)
                future=deque(sorted(future,key=lambda v:(v.arrive,v.serial)))
    duration=recovery(packets,target,t0)
    new=[p for p in packets if p.flow==target and t0 is not None and p.arrive>t0]
    tfinish=max(p.finish for p in packets if p.flow==target)
    def p95(values):
        return sorted(values)[(95*len(values)-1)//100]/1000 if values else None
    def count(deadline):
        return sum(p.size for p in packets if p.flow==target and p.serial>=WARM and p.finish<=deadline)
    return dict(seed=seed,shape=shape,method=method,target=target,selected=chosen,
        trigger_ns=t0,confirmed_us=None if duration is None else duration/1000,
        new_target_packets=len(new),qid3_packets=sum(p.qid==3 for p in packets),
        target_p95_us=p95([p.wait for p in new]),
        background_p95_us=p95([p.wait for p in packets if p.flow!=target and t0 is not None and p.arrive>t0]),
        target_completion_us=(tfinish-WARM*320000)/1000,
        target_bytes_by_40ms=count(WARM*320000+40_000_000)),packets


def write_csv(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(folder):
    folder.mkdir(exist_ok=True,parents=True)
    records=[]
    summary=[]
    with gzip.open(folder/"sim_packets.jsonl.gz","wt",encoding="utf-8") as log:
        for shape in SHAPES:
            for seed in range(10):
                for method in METHODS:
                    row,packets=simulate(seed,shape,method)
                    records.append(row)
                    log.write(json.dumps([shape,seed,method,[asdict(p) for p in packets]],separators=(',',':'))+'\n')
    for shape in SHAPES:
        for method in METHODS:
            group=[r for r in records if r['shape']==shape and r['method']==method]
            good=[r['confirmed_us'] for r in group if r['confirmed_us'] is not None]
            s=dict(source="OFFLINE",shape=shape,method=method,trials=len(group),
                   triggered=sum(r['trigger_ns'] is not None for r in group),recovered=len(good),
                   selected_target=sum(r['selected']==r['target'] for r in group),
                   min_us=min(good) if good else None,median_us=median(good) if good else None,
                   mean_us=sum(good)/len(good) if good else None,max_us=max(good) if good else None)
            for metric in ['target_p95_us','background_p95_us','target_completion_us','target_bytes_by_40ms']:
                values=[r[metric] for r in group if r[metric] is not None]
                s['median_'+metric]=median(values) if values else None
            summary.append(s)
    write_csv(folder/"sim_trials.csv",records)
    write_csv(folder/"sim_summary.csv",summary)
    print("OFFLINE",len(records),"trials",len(records)*400,"packets")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("out",type=Path)
    main(ap.parse_args().out)
