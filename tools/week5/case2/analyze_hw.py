import gzip,json,sys,csv,statistics
from pathlib import Path
from offline import *
from collections import Counter
folder=Path(__file__).resolve().parent.parent/'case2_results'
rows=[]
qs=Counter()
with gzip.open(folder/'hardware.gz') as f:
    cal=json.loads(next(f))
    base=cal['base']
    for n,line in enumerate(f,1):
        v=json.loads(line)
        raw=v.pop('raw')
        ps,t=trace(v['seed'],v['shape'])
        assert sorted(x['serial'] for x in raw)==list(range(400))
        trig=v['trigger_ns']
        for x in raw:
            p=ps[x['serial']]
            assert (x['trial'],x['method'],x['flow'],x['ident'],x['ip_len'])==(n,v['method'],p.flow,p.ident,p.size)
            assert x['requested']==x['queue'] in (0,3)
            qs[x['queue']]+=1
            p.arrive=(x['ingress']-raw[0]['ingress'])%2**32
            p.finish=p.arrive+(x['egress']-x['ingress'])%2**32
            p.start=max(p.arrive,p.finish-base)
        assert recovery(ps,t,trig)==v['recovery_ns']
        def p95(target):
            a=sorted(p.wait for p in ps if trig!=None and p.arrive>trig and (p.flow==t)==target)
            return a[(95*len(a)-1)//100]/1e6 if a else None
        rows.append(dict(v,target_ms=p95(True),bg_ms=p95(False),q3=sum(x['queue']==3 for x in raw),warm_ms=ps[200].arrive/1e6,depth=max(x['depth'] for x in raw),completion_ms=(max(p.finish for p in ps if p.flow==t)-ps[200].arrive)/1e6))
assert len(set((r['seed'],r['shape'],r['method']) for r in rows))==len(rows)==200
write_csv(folder/'hardware_trials.csv',rows)
print(base,qs)
summary=[]
for shape in SHAPES:
    for method in METHODS:
        b=[r for r in rows if r['method']==method and r['shape']==shape]
        assert len(b)==10
        def med(k):
            a=[r[k] for r in b if r[k]!=None]
            return round(median(a),3) if a else None
        summary.append(dict(shape=shape,method=method,triggered=sum(r['trigger_ns']!=None for r in b),success=sum(r['recovery_ns']!=None for r in b),target_ms=med('target_ms'),background_ms=med('bg_ms'),completion_ms=med('completion_ms')))
        print(*summary[-1].values())
write_csv(folder/'hardware_summary.csv',summary)
