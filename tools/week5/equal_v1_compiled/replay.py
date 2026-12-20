"""Deterministic offline vectors and golden results. Never opens a network socket."""
from pathlib import Path
from collections import Counter
from functools import lru_cache
import struct,sys,json,gzip,random
from design import split,hashes
from generate import METHODS,ET,R
sys.path.insert(0,str(R/'vendor'))
import pluspacket
PROBE=struct.Struct('!HBBHH4I4B3I')
LABEL=struct.Struct('!BBBBHBIBBBHIHH')
ETH=bytes.fromhex('020000000002020000000001')
limit={'cms':1,'queue':3}
magic={'cms':0x4531,'queue':0x4532}
@lru_cache(None)
def banks(seed):return split(seed)

def label(case,method,flow,value,serial):
    if method not in ET or value not in (0,limit[case]) or not 1<=flow<=10:raise ValueError()
    fields=(6,value,0) if case=='cms' else (2,0,value)
    func,bank,prio=fields
    return (ETH+struct.pack('!H',ET[method])+LABEL.pack(0x11,0,1,0,flow,func,0,bank,prio,0,0,serial,65535,0)).ljust(128,b'\0')

def packet(case,method,seed,flow,value,serial,ident,size):
    if not (1<=flow<=10 and 1<=ident<=255 and value in (0,limit[case]) and 104<=size<=1500):raise ValueError()
    p=PROBE.pack(magic[case],METHODS.index(method),ident,seed,serial,0,0,0,0,0,0,seed,value if method=='common' else 0,0,0,0)
    if case=='cms':p+=bytes(12)
    if method=='plus':
        psn=serial+1
        pse=serial if serial%2 else 0
        pl=pluspacket.new_extended_packet(False,False,False,flow,psn,pse,
            0x43 if case=='cms' else 0x42,pluspacket.PCF_INTEGRITY_FULL,bytes([value]),b'')
        p+=bytes(pl.to_bytes())
    ip=struct.pack('!BBHHHBBHII',0x45,0,size,serial,0x4000,64,17,0,0xc0000201,0xc0000202)
    c=sum(struct.unpack('!10H',ip))
    while c>>16:c=(c&65535)+(c>>16)
    ip=ip[:10]+struct.pack('!H',65535-c)+ip[12:]
    return (ETH+b'\x08\x00'+ip+struct.pack('!4H',40000+flow,443,size-20,0)+p).ljust(size+14,b'\0')

class Reference:
    """Packet-level oracle for the lab profile, fresh registers per trace."""
    def __init__(self,case,method):
        self.case=case;self.method=method
        self.cache=[0]*16
        self.rows=Counter();self.count=Counter();self.sums={};self.ring={}
    def receive(self,b,t):
        if len(b)<128:return None
        typ=int.from_bytes(b[12:14],'big')
        if typ!=0x800:
            if typ!=ET.get(self.method) or b[6:12]!=ETH[6:]:return None
            a=LABEL.unpack_from(b,14)
            v=a[7 if self.case=='cms' else 8]
            if a[0]!=17 or not 1<=a[4]<=10 or a[5]!=(6 if self.case=='cms' else 2) or v not in (0,limit[self.case]):return None
            self.cache[a[4]]=v
            return {'ack':True}
        flow,port,_,csum=struct.unpack_from('!4H',b,34)
        flow-=40000
        if b[14]!=69 or b[23]!=17 or int.from_bytes(b[20:22],'big')&0x3fff or b[26:34]!=bytes.fromhex('c0000201c0000202') or port!=443 or csum or not 1<=flow<=10:return None
        tag,mode,x,trial,serial,*other=PROBE.unpack_from(b,42)
        if tag!=magic[self.case] or mode!=METHODS.index(self.method) or not x:return None
        seed,hint=other[6:8]
        value=self.cache[flow]
        if self.method=='common':value=hint
        if self.method=='plus':
            flags,cat,psn,pse,kind,integrity,value=struct.unpack_from('!IQIIBBB',b,94 if self.case=='cms' else 82)
            if flags!=0xd8007ff1 or cat!=flow or not psn or kind!=(0x43 if self.case=='cms' else 0x42) or integrity!=7:return None
        if value not in (0,limit[self.case]):return None
        result=dict(flow=flow,serial=serial,requested=value,qid=value if self.case=='queue' else 0)
        if self.method=='sidekick':
            n,a,z=self.sums.get(flow,(0,0,0))
            result['prior']=[n,a,z]
            self.sums[flow]=(n+1,a+x,z+x*x)
        if self.method=='mazu':
            self.ring[flow,self.count[flow]%16]=(int.from_bytes(b[16:18],'big'),(t>>10)&0xffffffff)
        self.count[flow]+=1
        if self.case=='cms':
            cells=[(i,value*32+j) for i,j in enumerate(hashes(seed,flow)[:3])]
            result['old']=[self.rows[k] for k in cells]
            self.rows.update(cells)
        return result

def trace(case,method,seed,shape):
    rng=random.Random(7200+seed)
    target=1+seed%10
    flows=[]
    for i,n in enumerate([100,60]+[5]*8 if shape.startswith('skew') else [20]*10):
        flows+=[(target-1+i)%10+1]*n
    rng.shuffle(flows)
    ids=Counter()
    for j,f in enumerate(flows):
        # Barriers in all arms, even when no command is required.
        if j in (0,40,160) and method in ET:
            for k in range(1,11):
                val=(banks(seed)[k-1] if case=='cms' else 3*int(k==target)) if j==40 else 0
                yield None,label(case,method,k,val,j),None
        val=(banks(seed)[f-1] if case=='cms' else 3*int(f==target)) if 40<=j<160 else 0
        ids[f]+=1
        t=(j//20)*3400000+(j%20)*2000 if shape.endswith('burst') else j*170000
        yield t,packet(case,method,seed,f,val,j,ids[f],rng.randint(442,518)),val

def export(folder):
    folder.mkdir(exist_ok=False)
    for case in limit:
        for method in METHODS:
            with gzip.open(folder/(case+'_'+method+'.jsonl.gz'),'xt') as f:
                ref=Reference(case,method)
                for t,b,_ in trace(case,method,0,'uniform_stable'):
                    print(json.dumps(dict(offset_ns=t,frame=b.hex(),expect=ref.receive(b,t))),file=f)
if __name__=='__main__':export(Path(sys.argv[1]))

