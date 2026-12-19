"""Offline consistency checks on raw BFRT, sender logs and model decisions."""
import json
from pathlib import Path
import numpy as np
from mazu import read, vector, Detector, evaluate
from traffic import plan


def verify(folder):
    prev = read(folder,'baseline')
    assert prev['dev']==164 and not prev['queues']
    total = 0
    rows = {}
    for j in range(1,19):
        tx=read(folder,'tx'+str(j))
        now=read(folder,'win'+str(j))
        assert now['up'] and now['dev']==164
        count=20 if j==14 else 16
        duration=120 if j==15 else 1
        assert duration<=tx['elapsed']<duration+1
        assert len(tx['loop_ns'])==count*10
        total+=10*count
        assert now['queues']=={'0':total}
        expected=plan(800+j,'normal' if j<=12 else ('mixed' if j<=15 else 'drift'),count)
        rows[j]=[]
        for f in range(1,11):
            key=str(f)
            a,b=prev['flows'][key],now['flows'][key]
            sample=tx['flows'][key]
            assert sample==expected[f]
            lengths=sample['lengths']
            assert b['num']-a['num']==count and b['octets']-a['octets']==sum(lengths)
            assert b['length']==lengths[-16:]
            gaps=np.diff(b['ticks']) & 0xffffffff
            assert len(gaps)==15 and np.all(gaps>0)
            span=sum(gaps)*1024e-9
            assert abs(span-15*duration/count)<0.2,span
            rows[j].append((j,f,vector(a,b),sample['pattern'] in ['large','alternating']))
        prev=now
    assert prev==read(folder,'final')
    model=Detector(**read(folder,'model'))
    updated=Detector(**read(folder,'updated'))
    report=read(folder,'report')
    for name,detector,samples in [('test',model,rows[13]+rows[14]+rows[15]),
                                  ('before',model,rows[18]),('after',updated,rows[18])]:
        results=evaluate(detector,samples)
        assert results['counts']==report[name]['counts']
        for a,b in zip(results['predictions'],report[name]['predictions']):
            assert a['alarm']==b['alarm'] and np.isclose(a['score'],b['score'])
        print(name, results['counts'])
    ns=np.asarray(report['benchmark_ns'])
    assert ns.shape==(1000,3) and np.all(ns[:,0]+ns[:,1]==ns[:,2])
    print("frames",total,"feature vectors",sum(map(len,rows.values())))
    print("FVG+FFT, score, total in us (P50/P95/P99)")
    print(np.percentile(ns,[50,95,99],axis=0)/1000)
    from refine import refine,additional
    candidate,r2=refine(folder,additional(folder))
    saved=read(folder,'round2')
    assert read(folder,'end')==read(folder,'win33')
    assert np.isclose(candidate.threshold,read(folder,'updated2')['threshold'])
    for key in ['before','after']:
        assert r2[key]['counts']==saved[key]['counts']
        print("round2",key,r2[key]['counts'])
    print("cumulative frames",read(folder,'end')['queues']['0'])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Do not use -O for verification")
    verify(Path(__file__).resolve().parent.parent/'mazu_results')
