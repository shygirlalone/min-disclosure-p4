"""Verify all on-wire captures against BFRT totals without the switch."""
from pathlib import Path
import json
from statistics import median
from sidekick import encode,delta,decode

root = Path(__file__).resolve().parent.parent/'sidekick_results'
def load(name):
    return json.loads((root/(name+'.json')).read_text())

def rows(name):
    return [json.loads(l) for l in (root/(name+'.jsonl')).read_text().splitlines()]

def check_snapshot(snapshot):
    assert snapshot['up'] and snapshot['dev']==164
    assert snapshot['queues'].get('0',0)==frames and sum(snapshot['queues'].values())==frames
    for f, expected in state.items():
        assert all(values[1]==v and sum(values)==v for values,v in
            [(snapshot['flows'][str(f)][k],expected[i]) for i,k in enumerate(['num','first','second','latest'])])

state = {i:[0]*4 for i in range(1,11)}
frames=0
check_snapshot(load('baseline'))
functional=rows('smoke')+rows('live')
assert len(functional)==16
for row in functional:
    key=row['flow']
    assert row['before']==state[key]
    sent=list(range(1,row['count']+1))
    seen=[v for v in sent if v not in row['withheld']]
    if row['reverse']:seen.reverse()
    obs=delta(row['before'],row['after'])
    assert row['rust'] and row['backend']=='wire'
    assert obs==encode(seen)==tuple(row['feedback'])
    lost=decode(sent,obs)
    assert lost==row['lost']==(row['withheld'] if len(row['withheld'])<=2 else None)
    frames+=len(seen)+2
    state[key]=row['after']
    if lost:
        assert list(encode(seen+lost))==row['after_repair']
        frames+=len(lost)+1
        for x in lost:
            n,a,b,_=state[key]
            state[key]=[n+1,a+x,b+x*x,x]
check_snapshot(load('final'))
print('functional frames',frames)
samples=rows('bench')
assert len(samples)==105
for row in samples:
    key=row['flow']
    assert row['before']==state[key]
    sent=list(range(1,51))
    gap=row['missing']
    obs=delta(row['before'],row['after'])
    assert obs==encode([x for x in sent if x!=gap])
    assert decode(sent,obs)==row['lost']==[gap]
    assert delta(row['before'],row['final'])==(50,1275,42925,gap)
    frames+=53
    state[key]=row['final']
check_snapshot(load('bench_end'))
print('total frames',frames)
for field in ['feedback_loop_ns','ffi_decode_ns','rx_to_send_ns']:
    v=sorted(row[field] for row in samples if not row['warmup'])
    assert len(v)==100
    print(field,'median / p95 / p99 (us)',median(v)/1000,v[94]/1000,v[98]/1000)
