"""Controlled R4/Tofino experiment. Use only on the isolated loopback."""
import argparse
import gzip
import json
from pathlib import Path
import random
import socket
import struct
import sys
import time

from design import FLOWS, SHAPES, COUNTS, hashes, split, NSEED, METHODS
from mazu import Detector, vector
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/"vendor"))
import pluspacket as plus

NAMES=METHODS+("fixed46",)
PROBE=struct.Struct("!HBBHBB7I")
SRC=bytes.fromhex("020000000001")
MASK=2**32-1
CLOCK=time.monotonic_ns


def trace(seed,shape):
    rng=random.Random(41000+seed)
    ids=[f for f,n in zip(FLOWS,COUNTS[shape//2]) for _ in range(n)]
    rng.shuffle(ids)
    counts=[0]*10
    result=[]
    for f in ids:
        counts[f-1]+=1
        result.append((f,counts[f-1],480+rng.randint(-38,38)))
    return result


def packet(mac,f,seq,length,serial,mode,seed,bank=0):
    hdr=PROBE.pack(0x434d,mode,seed,serial,seq,0,*([0]*7))
    if mode==1:
        hdr+=plus.new_extended_packet(False,False,False,f,seq,0,0x43,3,bytes([bank]),b"").to_bytes()
    ip=struct.pack("!BBHHHBBHII",0x45,0,length,serial,0x4000,64,17,0,0xc0000201,0xc0000202)
    c=sum(struct.unpack("!10H",ip))
    while c>>16:c=(c&65535)+(c>>16)
    ip=ip[:10]+struct.pack("!H",c^65535)+ip[12:]
    udp=struct.pack("!HHHH",40000+f,443,length-20,0)
    return mac+SRC+b"\x08\x00"+ip+udp+hdr+bytes(length-28-len(hdr))


def label(mac,etype,f,bank,number):
    lab=struct.pack("!BBBBHBIBBBHIHH",0x11,0,1,0,f,6,0,bank,0,0,0,number,65535,0)
    return (mac+SRC+struct.pack("!H",etype)+lab).ljust(128,b"\0")


class Wire:
    def __init__(self,iface):
        self.sock=socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3))
        self.sock.bind((iface,3))
        self.mac=self.sock.getsockname()[4]
        self.sock.settimeout(1)

    def recv(self):
        stop=CLOCK()+2000000000
        while CLOCK()<stop:
            data,src=self.sock.recvfrom(2048)
            if src[2]!=socket.PACKET_OUTGOING and data[:12]==self.mac+SRC:
                return data
        raise TimeoutError("no return frame")

    def install(self,etype,banks,number):
        for f,b in enumerate(banks,1):
            data=label(self.mac,etype,f,b,number)
            self.sock.send(data)
            if self.recv()!=data:raise ValueError("control echo")

    def measure(self,trace_data,mode,seed,banks,burst):
        frames=[packet(self.mac,f,q,n,i,mode,seed,banks[f-1])
                for i,(f,q,n) in enumerate(trace_data)]
        rec=[]
        # Identical target average of 10 kpps. Send one frame per 100 us
        # or 20 back-to-back frames per 2 ms. Drain replies in short groups.
        origin=CLOCK()
        for j in range(0,200,20):
            group=frames[j:j+20]
            for i,p in enumerate(group):
                target=origin+(j+(0 if burst else i))*100000
                remain=target-CLOCK()
                if remain>400000:time.sleep((remain-160000)/1e9)
                while CLOCK()<target:pass
                self.sock.send(p)
            replies={}
            for _ in group:
                d=self.recv()
                serial=int.from_bytes(d[46:48],"big")
                if serial in replies or serial not in range(j,j+len(group)):
                    raise RuntimeError(("unexpected serial",serial,j))
                replies[serial]=d
            # Multiple NIC receive queues can deliver different flows out of order.
            for i,p in enumerate(group):
                d=replies[j+i]
                if d[:49]!=p[:49] or d[78:]!=p[78:]:
                    raise RuntimeError("damaged or reordered echo: "+d[:50].hex())
                rec.append(PROBE.unpack_from(d,42)[5:])
        return rec


def classify(model,items,obs):
    scores=[]
    for f in FLOWS:
        pairs=[(n,v[1]) for (flow,_,n),v in zip(items,obs) if flow==f]
        origin=pairs[0][1]
        data=dict(num=len(pairs),octets=sum(n for n,_ in pairs),
                  length=[n for n,_ in pairs[-16:]],
                  ticks=[((t-origin)&MASK)>>10 for _,t in pairs[-16:]])
        scores.append(model.score(vector(dict(num=0,octets=0),data)))
    top=sorted(range(10),key=lambda i:(-scores[i],i))[:4]
    return [int(i not in top) for i in range(10)],scores


def extract(seed,items,obs,banks,side):
    # Independently recover each bucket delta from observed previous values.
    cells={}
    quack={}
    for (f,seq,n),(bank,t,*values) in sorted(zip(items,obs),key=lambda z:(z[1][1]-obs[0][1]+2**31)&MASK):
        if bank!=banks[f-1]:raise ValueError(("bank",f,bank,banks))
        for row,h in enumerate(hashes(seed,f)[:3]):
            key=row*64+32*bank+h
            prev=values[row]
            start,stop=cells.get(key,(prev,prev))
            if stop!=prev:raise ValueError(("counter gap",key,stop,prev))
            cells[key]=(start,prev+1)
        if side:
            prev=values[3:]
            start,end=quack.get(f,(prev,prev))
            if end!=prev:raise ValueError(("quack gap",f,end,prev))
            quack[f]=(start,[prev[0]+1,prev[1]+seq,prev[2]+seq*seq])
    return cells,quack


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--iface",required=True)
    ap.add_argument("--out",required=True)
    ap.add_argument("--start",type=int,default=0)
    ap.add_argument("--end",type=int,default=NSEED)
    args=ap.parse_args()
    if not 0<=args.start<args.end<=NSEED:ap.error("seed range")
    model=Detector(**json.loads((HERE/"model.json").read_text()))
    wire=Wire(args.iface)
    with gzip.open(args.out,"xt",compresslevel=1) as stream:
        def save(data):
            stream.write(json.dumps(data,separators=(',',':'))+'\n')
        for seed in range(args.start,args.end):
            optimal=split(seed)
            # Newly observed previous window, separately captured for each profile.
            for shape in range(4):
                items=trace(seed,shape)
                previous=trace(seed+1000,shape)
                warm=wire.measure(previous,4,seed,[0]*10,shape%2)
                mazu,scores=classify(model,previous,warm)
                save([seed,shape,"warm",[x[1] for x in warm],scores,mazu])
                schemes=[optimal,optimal,[hashes(seed,f)[3] for f in FLOWS],mazu,[0]*4+[1]*6]
                order=list(range(5))
                random.Random(81000+4*seed+shape).shuffle(order)
                for m in order:
                    banks=schemes[m]
                    if m in (0,3,4):wire.install(0x4466 if m==3 else 0x4444,banks,4*seed+shape)
                    obs=wire.measure(items,0 if m==4 else m,seed,banks,shape%2)
                    cells,q=extract(seed,items,obs,banks,m==2)
                    save([seed,shape,NAMES[m],banks,cells,q,[v[1] for v in obs]])
            if (seed+1)%16==0:
                stream.flush()
                print("completed",seed+1,flush=True)
    wire.sock.close()


if __name__=="__main__":main()
