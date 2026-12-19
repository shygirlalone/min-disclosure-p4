"""Diagnostic replay of old and new benign regimes. Not a fresh test set."""
import argparse
from mazu import Detector, read, evaluate, vector, Path, json
from agent import Profiles


def check(folder):
    old=Detector(**read(folder,"model"))
    new=Detector(**read(folder,"updated2"))
    both=Profiles([old,new])
    result={}
    for label,indices in [('old',range(13,16)),('new',range(31,34))]:
        rows=[]
        for j in indices:
            prev=read(folder,'win'+str(j-1))
            now=read(folder,'win'+str(j))
            tx=read(folder,'tx'+str(j))
            for f in now['flows']:
                x=vector(prev['flows'][f],now['flows'][f])
                rows.append((j,int(f),x,tx['flows'][f]['pattern'] in ('large','alternating')))
        result[label]={key:evaluate(model,rows) for key,model in
                       [('original',old),('refit',new),('retained',both)]}
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    folder=parser.parse_args().folder
    result=check(folder)
    (folder/"profiles.json").write_text(json.dumps(result))
    for label,items in result.items():
        print(label,{key:val["counts"] for key,val in items.items()})
