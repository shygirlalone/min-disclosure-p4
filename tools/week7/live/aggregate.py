from pathlib import Path
import statistics as st,csv,json,sys
root=Path(__file__).resolve().parent
out=root/'results'
out.mkdir(exist_ok=True)
def save(name,columns,rows):
 with (out/name).open('w',newline='') as f:
  w=csv.writer(f);w.writerow(columns.split());w.writerows(rows)
def metrics(a):
 return [max(a),min(a),round(st.mean(a),3),st.median(a)]
rates=[];summary=[];lat=[];batches=[];raw=[];fb=[]
for m in ['min_disc','full','periodic','plus','sidekick','mazu']:
 files=[p for p in root.glob('w7q.*.'+m+'.txt') if p.stat().st_size]
 samples=[]
 for p in files:
  for line in p.read_text().splitlines():
   if line.startswith('lat '):
    rows=json.loads(line[4:])
    assert len(rows)==1000 and len(set(t[1] for t in rows))==1000
    if len(rows[0])==5 or not samples:samples=rows
   if line.startswith('rate '):
    rate,rep,sent,ns,tx,rx,ctrl=map(int,line.split()[2:])
    assert rate in (2,4,6,8,10) and sent==tx and rx<=tx
    rates.append([m,rate,rep+1,ns,tx,rx,ctrl,tx*2240/ns,rx*2240/ns,rx*2048/ns,tx-rx])
   if line.startswith('feedback '):
    fid,t,u,c,t2,u2=map(int,line.split()[1:])
    fb.append([fid,u-t,c,t2-u,u2-t2,u2-t])
 for rate in (2,4,6,8,10):
  g=[r for r in rates if r[:2]==[m,rate]]
  assert len(g)==3
  summary.append([m,rate]+[round(st.median([r[i] for r in g]),6) for i in [7,8,9]]+[round(min(r[8] for r in g),6),sum(r[10] for r in g)])
 raw.extend([[m]+t for t in samples])
 for i in range(11):
  rows=samples if i==10 else [t for t in samples if t[0]==i]
  assert len(rows)==(1000 if i==10 else 100)
  nic=[t[3]-t[2] for t in rows]
  chip=[t[4] for t in rows if len(t)==5]
  assert all(0<c<n for c,n in zip(chip,nic))
  result=[m,i+1 if i<10 else 'all',len(rows)]+(metrics(chip) if chip else ['']*4)+metrics(nic)
  (lat if i==10 else batches).append(result)
names='method batch n chip_max_ns chip_min_ns chip_avg_ns chip_p50_ns nic_max_ns nic_min_ns nic_avg_ns nic_p50_ns'
save('ex4.csv',names,lat)
save('ex4_batches.csv',names,batches)
save('packets.csv','method batch0 serial tx_ns rx_ns chip_ns',raw)
save('ex5.csv','method target_Gbps tx_wire_median rx_wire_median rx_frame_median rx_wire_min lost_packets',summary)
save('rates.csv','method target_Gbps trial ns tx_data rx_data ctrl tx_wire rx_wire rx_frame lost_packets',rates)
if fb:save('feedback.csv','flow report_loop_ns compute_ns response_to_probe_tx_ns confirmation_loop_ns closed_loop_ns',fb)
for row in lat+summary:
 if len(row)==11 or row[1]==10 or row[-1]:print(row)
