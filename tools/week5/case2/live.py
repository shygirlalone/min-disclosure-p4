import socket,time,sys,gzip,json,statistics
from offline import *
import wire
now=time.monotonic_ns
s=socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3))
s.bind(('enp101s0f1',3))
mac=s.getsockname()[4]
assert mac.hex()=='0c42a17ab391'
wire.ETH=mac+wire.ETH[6:]
s.setblocking(False)
def recv():
    try:
        d,a=s.recvfrom(2048)
        if a[2]!=4 and d[:12]==wire.ETH:return d
    except BlockingIOError:pass
def echo(d):
    s.send(d)
    until=now()+300000000
    while now()<until:
        v=recv()
        if v:return v
    raise TimeoutError()
cal=[]
for i in range(30):
    x=wire.parse(echo(wire.packet('PLUS',1,0,i,1,480,3*(i%2))))
    cal.append(asdict(x))
    assert x.queue==x.requested==3*(i%2),x
    time.sleep(.002)
base=int(median((v['egress']-v['ingress'])%2**32 for v in cal))
print('base',base,flush=True)
assert 0<base<100000
def trial(n,seed,shape,m):
    ps,t=trace(seed,shape)
    if m in ('min_disc','Mazu'):
        for f in range(1,11):
            d=wire.label(f,0,n,m=='Mazu')
            assert echo(d)==d
    frames={(p.serial,k):wire.packet(m,p.flow,n,p.serial,p.ident,p.size,k) for p in ps for k in ([0,3] if m=='PLUS' else [0])}
    pending=deque(ps)
    delivered=[]; raw=[]; seen={}; chosen=0; trig=None; start=None
    begin=now()
    while len(raw)<400:
        stamp=now()-begin
        if stamp>500000000:raise RuntimeError((n,m,len(raw),len(pending)))
        if pending and pending[0].arrive<=stamp:
            p=pending.popleft()
            p.qid=3 if p.flow==chosen else 0
            s.send(frames[p.serial,p.qid if m=='PLUS' else 0])
            continue
        d=recv()
        if not d or d[12:14]!=b'\x08\x00':continue
        x=wire.parse(d)
        p=ps[x.serial]
        assert x.trial==n and x.method==m and x.flow==p.flow and x.queue==x.requested==p.qid and x.ident==p.ident,(x,p)
        if start is None:start=x.ingress
        p.arrive=(x.ingress-start)%2**32
        p.finish=p.arrive+x.residence_ns
        p.start=p.arrive+max(0,x.residence_ns-base)
        if m=='Sidekick':
            origin=seen.setdefault(x.flow,x.sums)
            p.prior=tuple((a-b)%2**32 for a,b in zip(x.sums,origin))
            assert p.prior==quack(list(range(1,x.ident)))[:3]
        delivered.append(p);raw.append(asdict(x))
        if trig is None and p.flow==t and p.serial>=200 and p.wait>=TRIGGER:
            trig=p.finish
            chosen=decision(m,t,delivered)
            if chosen and m!='PLUS':s.send(wire.label(chosen,3,n,m=='Mazu'))
            if m=='Sidekick':
                at=now()-begin
                for a in pending:
                    if a.flow==t:a.arrive+=max(0,a.arrive-at)
                pending=deque(sorted(pending,key=lambda a:(a.arrive,a.serial)))
    assert len(set(x['serial'] for x in raw))==400
    return dict(seed=seed,shape=shape,method=m,target=t,selected=chosen,trigger_ns=trig,recovery_ns=recovery(ps,t,trig),raw=raw)
with gzip.open(sys.argv[1],'xt') as out:
    print(json.dumps(dict(cal=cal,base=base)),file=out)
    n=0
    for seed in range(int(sys.argv[2])):
        for shape in SHAPES:
            for i in range(5):
                n+=1
                v=trial(n,seed,shape,METHODS[(seed+i)%5])
                print(json.dumps(v),file=out)
                if n<=5:print(n,v['trigger_ns'],v['recovery_ns'],max(x['depth'] for x in v['raw']),flush=True)
    print('done',n)
