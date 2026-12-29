"""Offline analysis. No network access."""
import csv,sys,statistics as st
from pathlib import Path

def analyze(directory,output):
    with (output/'ex4_history.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['version','method','block','count','max_ns','min_ns','mean_ns','median_ns'])
        for m in ('min_disc','plus','sidekick','mazu'):
            with (directory/('eq_queue_'+m+'.csv')).open() as src:
                rows=list(csv.DictReader(src))
            assert len(rows)==1100
            times=[]
            for i,r in enumerate(rows[100:],100):
                assert int(r['serial'])==i and r['requested']==r['qid']=='3'
                dt=(int(r['egress'])-int(r['ingress']))%2**32
                assert 0<dt<int(r['rx_ns'])-int(r['tx_ns'])
                times.append(dt)
            for idx,values in enumerate([times]+[times[j:j+100] for j in range(0,1000,100)]):
                writer.writerow(['Week6_Q3',m,idx or 'all',len(values),max(values),min(values),st.mean(values),st.median(values)])
    with (output/'ex5_plan.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['wire_target_gbps','frame_excl_fcs_B','target_pps','ideal_l2_excl_fcs_gbps','ideal_gap_ns','measured_rx_gbps','status'])
        for g in (2,4,6,8,10):
            pps=g*1e9/(8*(256+4+8+12))
            writer.writerow([g,256,round(pps,3),round(pps*256*8/1e9,6),round(1e9/pps,3),'','pending'])
if __name__=='__main__':
    t=Path(__file__).resolve().parent
    analyze(Path(sys.argv[1]) if len(sys.argv)>1 else t/'week6/q3_20261226/raw',t/'week7')
