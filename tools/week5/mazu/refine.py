"""Second feedback round, fixed split. No threshold selection on test samples."""
import json
import argparse
from pathlib import Path
from mazu import read, Detector, vector, evaluate
from traffic import plan


def additional(folder):
    return {name+str(i):read(folder,name+str(i)) for name in ('tx','win') for i in range(19,34)}


def refine(folder,data):
    old=Detector(**read(folder,'updated'))
    prev=read(folder,'win18')
    rows={}
    for j in range(19,34):
        snapshot=data['win'+str(j)]
        truth=data['tx'+str(j)]
        expected=plan(800+j,'drift',16)
        if not snapshot['up'] or snapshot['dev']!=164 or snapshot['queues']!={'0':2920+160*(j-18)}:
            raise ValueError("bad hardware counters")
        if len(truth['loop_ns'])!=160 or not 1<=truth['elapsed']<2:
            raise ValueError("invalid traffic window")
        rows[j]=[]
        for f in range(1,11):
            a,b=prev['flows'][str(f)],snapshot['flows'][str(f)]
            if (truth['flows'][str(f)]!=expected[f] or b['length']!=expected[f]['lengths']
                    or b['num']-a['num']!=16 or b['octets']-a['octets']!=sum(b['length'])
                    or len(set(b['ticks']))!=16):
                raise ValueError("invalid or unverified normal flow")
            rows[j].append((j,f,vector(a,b),False))
        prev=snapshot
    def select(start,end):
        return [x for j in range(start,end+1) for _,_,x,_ in rows[j]]
    new,rate=old.update(select(19,26),select(27,30))
    tests=rows[31]+rows[32]+rows[33]
    before=evaluate(old,tests)
    after=evaluate(new,tests)
    report=dict(trigger_fpr=rate,updated=new is not old,before=before,after=after,
                needs_more_feedback=after['counts']['fp']/len(tests)>0.1)
    return new,report


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('--bundle',type=Path)
    args=ap.parse_args()
    model,report=refine(args.folder,json.loads(args.bundle.read_text()) if args.bundle else additional(args.folder))
    (args.folder/'round2.json').write_text(json.dumps(report))
    (args.folder/'updated2.json').write_text(json.dumps(model.to_dict()))
    print(report['trigger_fpr'],report['updated'],report['before']['counts'],
          report['after']['counts'],report['needs_more_feedback'])
