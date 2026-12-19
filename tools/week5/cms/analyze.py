"""Decode physical bucket deltas and verify against independent BFRT snapshots."""
import csv
import gzip
import itertools
import json
from functools import lru_cache
from pathlib import Path
from collections import Counter,defaultdict
import statistics
import sys
import numpy as np
from trial import NAMES, trace, classify, Detector, HERE
from design import FLOWS, SHAPES, hashes, split, COUNTS, NSEED

hashes=lru_cache(None)(hashes)
split=lru_cache(None)(split)
def load(folder,name):
    return json.loads((folder/(name+".json")).read_text())


def write(folder,name,rows):
    with (folder/name).open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.DictWriter(out,list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def ratio(a,b):
    return None if not b else a/b


def analyze(folder,files,first,last,lo,hi,save=True):
    model=Detector(**load(HERE,"model"))
    base=load(folder,first)
    end=load(folder,last)
    assert base['up'] and end['up'] and base['dev']==end['dev']==164
    accum=sum(base['rows'],[])
    side=base['flows']
    data=[]
    groups=defaultdict(list)
    gaps=defaultdict(list)
    workloads=set()
    checks=0
    for filename in files:
        with gzip.open(folder/filename,'rt') as stream:
            for raw in stream:
                v=json.loads(raw)
                seed,shape,name=v[:3]
                assert lo<=seed<hi and 0<=shape<4
                if name=='warm':
                    s,t=seed,shape
                    items=trace(seed+1000,shape)
                    assert len(v[3])==200
                    latest={}
                    for (f,seq,n),stamp in zip(items,v[3]):
                        if f in latest:
                            assert 0<((stamp-latest[f])&0xffffffff)<2**31
                        latest[f]=stamp
                    rank,scores=classify(model,items,[(0,x) for x in v[3]])
                    assert np.allclose(scores,v[4],rtol=1e-7) and rank==v[5]
                    checks+=1
                    continue
                assert (s,t)==(seed,shape) and name in NAMES
                assert (s,t,name) not in workloads
                workloads.add((s,t,name))
                banks,cells,ack,ts=v[3:]
                h=[hashes(seed,f) for f in FLOWS]
                truth=COUNTS[shape//2]
                expected=[split(seed),split(seed),[u[3] for u in h],rank,[0]*4+[1]*6][NAMES.index(name)]
                assert banks==expected
                assert len(ts)==sum(truth)
                # Order by ASIC arrival, unwrapping around the first packet.
                rel=(np.array(ts,dtype=np.int64)-ts[0]+2**31) % 2**32 - 2**31
                intervals=np.diff(np.sort(rel))
                assert 0<intervals.sum()<2**31
                gaps[(shape,name)].append((np.std(intervals)/np.mean(intervals),intervals.sum()/1e6))
                # Estimate only from old counter values returned by Tofino.
                delta={}
                for k,(a,b) in cells.items():
                    i=int(k)
                    assert accum[i]==a and b>a,(filename,seed,name,i,accum[i],a,b)
                    accum[i]=b
                    delta[i]=b-a
                expected_counts=Counter()
                for f,n in zip(FLOWS,truth):
                    addresses=[64*r+32*banks[f-1]+h[f-1][r] for r in range(3)]
                    samples=[delta[i] for i in addresses]
                    for i in addresses:expected_counts[i]+=n
                    estimate=min(samples)
                    assert estimate>=n
                    row=dict(seed=seed,shape=SHAPES[shape],method=name,flow=f,
                             bank=banks[f-1],row0=samples[0],row1=samples[1],row2=samples[2],
                             truth=n,estimate=estimate,err=estimate-n,relative=(estimate-n)/n)
                    groups[(shape,name)].append(row)
                    data.append(row)
                    if name=='Sidekick':
                        a,b=ack[str(f)]
                        assert a==side[str(f)]
                        assert [y-x for x,y in zip(a,b)]==[n,n*(n+1)//2,n*(n+1)*(2*n+1)//6]
                        side[str(f)]=b
                assert delta==expected_counts
    assert checks==4*(hi-lo) and len(workloads)==checks*5
    assert accum==sum(end['rows'],[]) and side==end['flows']
    assert end['queues']['0']-base['queues'].get('0',0)==checks*(6*200+30)
    summary=[]
    for shape,name in itertools.product(range(4),NAMES):
        rows=groups[(shape,name)]
        n=len(rows)
        tp=fp=fn=tn=0
        for r in rows:
            actual=r['truth']>=30
            positive=r['estimate']>=30
            tp+=int(actual and positive)
            tn+=int(not actual and not positive)
            fp+=int(not actual and positive)
            fn+=int(actual and not positive)
        full=sum(r['err']>0 for r in rows)
        cv,span=zip(*gaps[(shape,name)])
        summary.append(dict(shape=SHAPES[shape],method=name,n=n,over=full,
            exact=1-full/n,MAE=sum(r['err'] for r in rows)/n,
            MRE=sum(r['relative'] for r in rows)/n,max_over=max(r['err'] for r in rows),
            TP=tp,FP=fp,TN=tn,FN=fn,ACC=(tp+tn)/n,precision=ratio(tp,tp+fp),
            recall=ratio(tp,tp+fn),F1=ratio(2*tp,2*tp+fp+fn) if tp+fn else None,
            median_gap_cv=statistics.median(cv),median_span_ms=statistics.median(span)))
    if save:
        write(folder,'flows.csv',data)
        write(folder,'summary.csv',summary)
        if any(x['err'] for x in data):
            write(folder,'errors.csv',[x for x in data if x['err']])
        (folder/'summary.json').write_text(json.dumps(summary,indent=2))
    print('PASS',checks,'profiles,',len(workloads),'runs,',len(data),'estimates,',end['queues']['0']-base['queues'].get('0',0),'frames')
    for a in summary:print(a['shape'],a['method'],a['over'],round(a['MRE']*100,4),a['FP'],round(a['median_gap_cv'],2))
    return summary


if __name__=='__main__':
    if not __debug__:raise RuntimeError("Checks require normal Python mode")
    d=Path(sys.argv[1]) if len(sys.argv)>1 else HERE.parent/"cms_results"
    cfg=load(d,'manifest')
    analyze(d,**cfg)
