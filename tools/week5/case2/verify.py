"""Audit the saved offline event traces and compute the target-only queue bound."""
import csv
import gzip
import json
from pathlib import Path
from statistics import median
from offline import Packet, recovery, BPS, WARM, LOW, METHODS, SHAPES, TRIGGER, write_csv
from wire import packet,parse


def check(root):
    if not __debug__: raise RuntimeError("Do not disable assertions")
    rows=list(csv.DictReader((root/"sim_trials.csv").open(encoding="utf-8-sig")))
    assert len(rows)==200
    seen=set()
    ref={}
    bounds=[]
    with gzip.open(root/"sim_packets.jsonl.gz","rt") as stream:
        for j,line in enumerate(stream):
            shape,seed,method,raw=json.loads(line)
            row=rows[j]
            key=(shape,seed,method)
            assert key==(row['shape'],int(row['seed']),row['method']) and key not in seen
            seen.add(key)
            ps=[Packet(**p) for p in raw]
            assert len(ps)==400 and [p.serial for p in ps]==list(range(400))
            target=int(row["target"])
            t0=int(row["trigger_ns"])
            same=[(p.serial,p.flow,p.size,p.offered,p.ident) for p in ps]
            assert ref.setdefault((shape,seed),(t0,same))==(t0,same)
            assert t0==min(p.finish for p in ps if p.flow==target and p.wait>=TRIGGER)
            next_free=0
            for p in sorted(ps,key=lambda p:p.start):
                assert p.start>=max(next_free,p.arrive)
                assert p.finish-p.start==(p.size+38)*8*10**9//BPS
                next_free=p.finish
                b=packet(method,p.flow,j,p.serial,p.ident,p.size,p.qid if method=="PLUS" else 0)
                rec=parse(b)
                assert (rec.trial,rec.serial,rec.flow,rec.ip_len)==(j,p.serial,p.flow,p.size)
            t=recovery(ps,target,t0)
            assert (t is None and not row["confirmed_us"]) or (t is not None and t/1000==float(row["confirmed_us"]))
            if method=="min_disc":
                # Optimistic bound: idle port at trigger, no background or old packets.
                free=t0
                best=run=0
                waits=[]
                for p in ps:
                    if p.flow!=target or p.arrive<=t0:continue
                    at=max(free,p.arrive)
                    delay=at-p.arrive
                    assert delay<=p.wait
                    free=at+p.finish-p.start
                    waits.append(delay)
                    run=run+1 if delay<=LOW else 0
                    best=max(best,run)
                bounds.append(dict(shape=shape,seed=seed,best_streak=best,
                                   ideal_max_wait_us=max(waits)/1000))
    assert len(seen)==200 and len(ref)==40
    write_csv(root/'sim_target_only.csv',bounds)
    for shape in SHAPES:
        lengths=[x['best_streak'] for x in bounds if x['shape']==shape]
        print(shape,"best streak without background",min(lengths),median(lengths),max(lengths))
    print("Verified 200 OFFLINE trials and 80000 packet encodings")


if __name__=="__main__":
    check(Path(__file__).resolve().parent.parent/"case2_results")
