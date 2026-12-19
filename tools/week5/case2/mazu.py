"""Mazu-inspired dual-plane one-class detector. NumPy only, Python 3.8+."""
import argparse
import json
import time
from pathlib import Path
import numpy as np

MASK = (1 << 32)-1


def vector(prev, now):
    """FVG input is a pair of hardware observations. Never reads sender labels."""
    packets = (now["num"]-prev["num"]) & MASK
    volume = (now["octets"]-prev["octets"]) & MASK
    if not 1 <= packets <= 1000000 or not 28*packets <= volume <= 1500*packets:
        raise ValueError("empty window or inconsistent flow counters")
    n = min(packets,16)
    sizes = np.asarray(now["length"][-n:],dtype=float)
    times = np.asarray(now["ticks"][-n:],dtype=np.int64)
    if len(sizes)!=n or len(times)!=n or np.any((sizes<28)|(sizes>1500)):
        raise ValueError("bad sequence")
    if packets<=16 and volume!=sizes.sum():
        raise ValueError("length sum mismatch")
    gaps = np.diff(times) & MASK
    unit = max(1.,float(np.median(gaps))) if len(gaps) else 1.
    relative = np.log1p(gaps/unit)-np.log(2.)
    # Rows: scaled packet size, relative inter-arrival time, change in size.
    matrix = np.zeros((3,16))
    matrix[0,:n] = sizes/1500
    matrix[1,1:n] = relative
    matrix[2,1:n] = np.diff(sizes)/1500
    magnitudes = np.abs(np.fft.fft2(matrix,norm="ortho"))[:,:9]
    return np.concatenate(([np.log1p(packets),volume/packets/1500,sizes.std()/1500],
                            magnitudes.ravel()))


class Detector:
    """Robust diagonal distance to a benign profile, held-out quantile threshold."""
    def __init__(self, center, scale, threshold):
        self.center = np.asarray(center,dtype=float)
        self.scale = np.asarray(scale,dtype=float)
        self.threshold = float(threshold)

    def score(self, x):
        return float(np.mean(np.square((x-self.center)/self.scale)))

    def infer(self, x):
        score = self.score(x)
        return score,score>self.threshold

    def to_dict(self):
        return dict(center=self.center.tolist(),scale=self.scale.tolist(),threshold=self.threshold)

    @classmethod
    def fit(cls, benign, calibration):
        if len(benign)<5 or len(calibration)<5:
            raise ValueError("insufficient benign samples")
        center = np.median(benign,axis=0)
        mad = np.median(np.abs(np.asarray(benign)-center),axis=0)
        # A packet count scale of 0.2 permits minor variations in window occupancy.
        scale = np.maximum(1.4826*mad,0.005)
        scale[0] = max(scale[0],0.2)
        model = cls(center,scale,0.)
        model.threshold = float(np.quantile([model.score(x) for x in calibration],0.99))
        return model

    def update(self, verified_normal, verified_calibration, trigger=0.1):
        if not len(verified_normal):
            raise ValueError("verified labels required")
        rate = sum(self.infer(x)[1] for x in verified_normal)/len(verified_normal)
        if rate<=trigger:
            return self,rate
        return self.fit(verified_normal,verified_calibration),rate


def read(folder,name):
    return json.loads((folder/(name+".json")).read_text())


def evaluate(model, records):
    counts = dict(tp=0,tn=0,fp=0,fn=0)
    predictions = []
    for batch,flow,x,truth in records:
        score,alarm = model.infer(x)
        counts[("t" if alarm==truth else "f")+("p" if alarm else "n")]+=1
        predictions.append(dict(window=batch,flow=flow,alarm=alarm,score=score,abnormal=truth))
    return dict(counts=counts,predictions=predictions)


def benchmark(model,pairs):
    measurements=[]
    for i in range(1050):
        prev,now = pairs[i%len(pairs)]
        start = time.perf_counter_ns()
        x = vector(prev,now)
        split = time.perf_counter_ns()
        model.infer(x)
        end = time.perf_counter_ns()
        if i>=50:
            measurements.append([split-start,end-split,end-start])
    return measurements


def analyse(folder):
    prev = read(folder,"baseline")
    rows = {}
    pairs = []
    for j in range(1,19):
        now,tx = read(folder,"win"+str(j)),read(folder,"tx"+str(j))
        rows[j] = []
        for f in range(1,11):
            a,b = prev["flows"][str(f)],now["flows"][str(f)]
            x = vector(a,b)
            # Ground truth is read only after constructing the feature vector.
            truth = tx["flows"][str(f)]["pattern"]
            if j<=12 and truth!="normal":
                raise ValueError("unverified training sample")
            if j>=16 and truth!="new_normal":
                raise ValueError("unverified feedback")
            rows[j].append((j,f,x,truth in ("large","alternating")))
            if 13<=j<=15:
                pairs.append((a,b))
        prev=now
    def features(lo,hi):
        return [x for j in range(lo,hi+1) for _,_,x,_ in rows[j]]
    model = Detector.fit(features(1,8),features(9,12))
    mixed = sum((rows[j] for j in range(13,16)),[])
    updated,rate = model.update(features(16,16),features(17,17))
    report = dict(test=evaluate(model,mixed),trigger_fpr=rate,updated=updated is not model,
                  before=evaluate(model,rows[18]),after=evaluate(updated,rows[18]),
                  benchmark_ns=benchmark(model,pairs))
    for name,data in [("model",model.to_dict()),("updated",updated.to_dict()),("report",report)]:
        (folder/(name+".json")).write_text(json.dumps(data,allow_nan=False))
    print("test",report["test"]["counts"],"drift",rate,"before",report["before"]["counts"],
          "after",report["after"]["counts"])
    print("FVG+FFT / scoring / total us (p50,p95,p99)")
    print(np.percentile(report["benchmark_ns"],[50,95,99],axis=0)/1000)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("--predict",nargs=3,metavar=("MODEL","BEFORE","AFTER"),
                        help="score two BFRT snapshots using saved model (basenames without .json)")
    args=parser.parse_args()
    if args.predict:
        params,prev,now=[read(args.folder,n) for n in args.predict]
        model=Detector(**params)
        for f,current in now["flows"].items():
            old=prev["flows"][f]
            if current["num"]!=old["num"]:
                print(f,model.infer(vector(old,current)))
    else:
        analyse(args.folder)
