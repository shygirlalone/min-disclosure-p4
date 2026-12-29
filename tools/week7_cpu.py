"""CPU only. Time one policy invocation or cached range check per sample."""
import csv,statistics
from time import perf_counter_ns
from tools.md_policy import decide,validity,covers
from pathlib import Path

def benchmark():
    x=dict(remaining_bytes=160000,deadline_ms=1,weight=1,loss_ratio=0,capacity_bps=1000000000)
    reports=[dict(queue_level=q,load_level=4,path_level=15) for q in range(16)]
    values=[validity(r,x) for r in reports]
    def base(i):
        return decide(reports[i],x)
    def fresh(i):
        return base(i),validity(reports[i],x)
    def cached(i):
        return base(i),values[i] if covers(values[i],reports[i]) else validity(reports[i],x)
    assert all(fresh(i)==cached(i) for i in range(16))
    jobs=[base,fresh,cached]
    results={f.__name__:[] for f in jobs}
    for k in range(11):
        for f in jobs[k%3:]+jobs[:k%3]:
            start=perf_counter_ns()
            for j in range(1024):
                f(j%16)
            us=(perf_counter_ns()-start)/1024000
            if k: results[f.__name__].append(us)
    with Path(__file__).with_name('week7').joinpath('ex4_cpu.csv').open('w',newline='') as stream:
        out=csv.writer(stream)
        out.writerow(['component','max_us','min_us','mean_us','median_us']+['batch_'+str(i+1) for i in range(10)])
        for key,t in results.items():
            out.writerow([key]+[round(v,6) for v in [max(t),min(t),statistics.mean(t),statistics.median(t)]+t])
if __name__=='__main__':benchmark()
