"""Offline component benchmark. Output batch means in microseconds."""
from time import perf_counter_ns
from statistics import mean,median
from tools.md_policy import validity,decide

if __name__=="__main__":
    demand=dict(remaining_bytes=160000,deadline_ms=1,weight=1,loss_ratio=0,capacity_bps=1000000000)
    reports=[dict(queue_level=q,load_level=4,path_level=15) for q in range(16)]*64
    def batch():
        start=perf_counter_ns()
        for r in reports:
            decide(r,demand)
            validity(r,demand)
        return (perf_counter_ns()-start)/len(reports)/1000
    batch()
    samples=[batch() for i in range(10)]
    print("batch,mean_us")
    for i,v in enumerate(samples,1):
        print(i,v,sep=",")
    for f in (max,min,median,mean):
        print(f.__name__,f(samples),sep=",")
