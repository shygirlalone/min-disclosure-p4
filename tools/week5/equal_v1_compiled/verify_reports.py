from pathlib import Path
import sys,csv,json,hashlib
from summarize import collect
root=Path(__file__).resolve().parent
reports=root/'reports'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if not __debug__:raise RuntimeError("Run without -O")
def read(file):
    with (root/file).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
computed=list(collect(reports))
expected=read('resource_cycles.csv')
audit=read('audit.csv')
assert len(computed)==len(expected)==len(audit)==16
assert len({r['run_id'] for r in computed})==16
for r,e,a in zip(computed,expected,audit):
    n=r['target']
    assert {k:str(v) for k,v in r.items()}==e
    assert all(a[k]==v for k,v in e.items())
    logs=reports/n/n/'tofino/pipe/logs'
    assert sha(logs/'metrics.json')==a['metrics_sha256']
    assert sha(reports/'sources'/(n+'.p4'))==a['source_sha256']
    assert sha(root/'p4'/(n+'.p4'))==a['source_sha256']
    assert len(a['binary_sha256'])==64
    log=(reports/n/'compile.log').read_text(encoding='utf-8')
    assert 'Number of ERRORs: 0' in log and 'Number of WARNINGs: '+a['warnings'] in log
    assert '[100%] Built target '+n in log and 'Internal compiler error' not in log
    # Physical blocks by object and logical table IDs by stage, checked independently.
    text=(logs/'mau.resources.log').read_text(encoding='utf-8')
    objects=[]
    for line in text.split('Allocated Resource Usage')[-1].splitlines():
        c=[x.strip() for x in line.split('|')[1:-1]]
        if len(c)==13 and c[1].isdigit():objects.append(list(map(int,c[5:8])))
    assert list(map(sum,zip(*objects)))==[r['srams'],r['tcams'],r['map_rams']],n
    assert sum(int(c[-1]) for l in text.split('Totals')[0].splitlines() if (c:=[x.strip() for x in l.split('|')[1:-1]]) and c[0].isdigit())==r['logical_tables']
for prefix in ('eq_queue','eq_cms','md'):
    assert read(prefix+'.csv')==[a for a in audit if a['target'].startswith(prefix+'_')]
print('16 unique runs, 3 groups, sources, metrics, memory totals and compiler cycles verified')
