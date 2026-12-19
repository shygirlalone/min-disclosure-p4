"""Consume timestamp-ordered BFRT JSON lines and emit per-flow anomaly events."""
import argparse
import json
from pathlib import Path
import sys
from mazu import Detector, vector


class Profiles:
    """Optional lab extension. Retain independently verified normal regimes."""
    def __init__(self, models):
        if not models or any(m.threshold<=0 for m in models):
            raise ValueError("require calibrated models")
        self.models=models

    def infer(self,x):
        ratio=min(m.score(x)/m.threshold for m in self.models)
        return ratio,ratio>1.


class Agent:
    def __init__(self,model):
        self.model=model
        self.prev=None

    def consume(self,snapshot):
        if snapshot["dev"]!=164 or not snapshot["up"]:
            raise ValueError("wrong or inactive capture port")
        events=[]
        if self.prev is not None:
            for f,now in snapshot["flows"].items():
                old=self.prev["flows"][f]
                if now["num"]==old["num"]:
                    continue
                features=vector(old,now)
                score,alarm=self.model.infer(features)
                events.append(dict(flow=int(f),score=score,alarm=alarm))
        self.prev=snapshot
        return events


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("model",type=Path,nargs="+")
    args=ap.parse_args()
    models=[Detector(**json.loads(path.read_text())) for path in args.model]
    detector=Agent(models[0] if len(models)==1 else Profiles(models))
    for line in sys.stdin:
        if line.strip():
            print(json.dumps(detector.consume(json.loads(line))),flush=True)
