import csv, hashlib, json, statistics
from pathlib import Path

root = Path(__file__).resolve().parent
for name, digest in json.loads((root/'SHA256.json').read_text(encoding='utf8')).items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest() == digest, name
with (root/'summary.csv').open(encoding='utf8') as f:
    groups = list(csv.DictReader(f))
assert {g['method'] for g in groups} == {'min_disc','plus','sidekick','mazu'} and len(groups)==4
for group in groups:
    with (root/'raw'/('eq_queue_'+group['method']+'.csv')).open() as f:
        rows = [list(map(int,r)) for r in list(csv.reader(f))[1:]]
    assert len(rows)==1100
    for i,(serial,tx,rx,start,end,req,qid) in enumerate(rows):
        assert serial==i and req==qid==(3 if 20<=i<80 or i>=100 else 0)
        assert 0 < (end-start)%2**32 < rx-tx and (not i or tx>rows[i-1][2])
    rows=rows[100:]
    assert round(999e9/(rows[-1][1]-rows[0][1]),3)==float(group['pps'])
    for key,values in [('chip',[(r[4]-r[3])%2**32 for r in rows]),('nic',[r[2]-r[1] for r in rows])]:
        for fun in (max,min,statistics.mean,statistics.median):
            assert fun(values)==float(group[key+'_'+fun.__name__+'_ns'])
    print(group['method'],len(rows),'OK')
