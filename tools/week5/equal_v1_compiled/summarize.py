"""Consume a completed build.sh directory. Do not estimate failed builds."""
from pathlib import Path
import csv,hashlib,json,re,sys
R=Path(__file__).resolve().parent
def collect(root):
    for name in ('manifest.json','targets.txt'):
        if (root/name).read_bytes()!=(R/name).read_bytes():raise ValueError(name)
    for name,h in json.loads((R/'manifest.json').read_text()).items():
        p=root/'sources'/Path(name).relative_to('p4')
        if hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError(name)
    records={}
    for n in (R/'targets.txt').read_text().splitlines():
        p=root/n/n/'tofino/pipe/logs'
        d=json.loads((p/'metrics.json').read_text())
        if (d['target'],d['compiler_version'],d['program_name'])!=('tofino','9.10.0',n+'.p4'):raise ValueError(n)
        if d['run_id'] not in (p/'mau.resources.log').read_text():raise ValueError(n)
        m=d['mau'];tab=(p/'table_summary.log').read_text()
        if int(re.search(r'Number of tables allocated: (\d+)',tab)[1])!=m['logical_tables']:raise ValueError(n)
        r={k:m[k] for k in ('srams','tcams','map_rams','logical_tables','action_bus_bytes','exact_crossbar_bytes','ternary_crossbar_bytes')}
        for g in ('ingress','egress'):
            r[g+'_stages']=int(re.search('Number of stages for '+g+r' table allocation: (\d+)',tab)[1])
            r[g+'_cycles']=next(a['cycles'] for a in m['latency'] if a['gress']==g)
        r['cycles_sum']=r['ingress_cycles']+r['egress_cycles']
        records[n]=(d['run_id'],r)
    for n,(rid,r) in records.items():
        base='md_original' if n.startswith('md_') else '_'.join(n.split('_')[:2])+'_common'
        yield dict(target=n,run_id=rid,baseline=base,**r,**{'delta_'+k:v-records[base][1][k] for k,v in r.items()})
if __name__=='__main__':
    rows=list(collect(Path(sys.argv[1])))
    with Path(sys.argv[2]).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)

