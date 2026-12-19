"""Case 2 laboratory packet codec. No network access."""
import struct
from dataclasses import dataclass
import plus
from proto.constants import FUNC_PRIORITY_SET

METHODS = ("min_disc", "PLUS", "Sidekick", "Mazu", "FIFO")
PROBE = struct.Struct("!HBBHH4IBBH3I")
LABEL = struct.Struct("!BBBBHBIBBBHIHH")
MASK32 = (1 << 32) - 1
ETH = bytes.fromhex("020000000002020000000001")


def label(flow, priority, trial, mazu=False):
    if not 1 <= flow <= 10 or priority not in (0,3):
        raise ValueError("unsupported action")
    return (ETH + struct.pack("!H",0x4466 if mazu else 0x4444) +
            LABEL.pack(0x11,0,1,0,flow,FUNC_PRIORITY_SET,0,0,priority,0,0,trial,65535,0)).ljust(128,b"\0")


def packet(method, flow, trial, serial, ident, ip_len, priority=0):
    if not (1<=flow<=10 and 1<=ident<=255 and 91<=ip_len<=1500):
        raise ValueError("out of range")
    if priority not in (0,3) or (method!="PLUS" and priority):
        raise ValueError("only PLUS carries a per-packet priority")
    p=PROBE.pack(0x5132,METHODS.index(method),ident,trial,serial,*([0]*10))
    if method=="PLUS":
        p+=plus.encode(flow,serial+1,priority=priority)
    ip=struct.pack("!BBHHHBBHII",0x45,0,ip_len,serial,0x4000,64,17,0,0xc0000201,0xc0000202)
    checksum=sum(struct.unpack("!10H",ip))
    while checksum>>16:
        checksum=(checksum&65535)+(checksum>>16)
    ip=ip[:10]+struct.pack("!H",65535-checksum)+ip[12:]
    udp=struct.pack("!HHHH",40000+flow,443,ip_len-20,0)
    return (ETH+b"\x08\x00"+ip+udp+p).ljust(ip_len+14,b"\0")


@dataclass
class Sample:
    method:str
    flow:int
    trial:int
    serial:int
    ident:int
    ip_len:int
    ingress:int
    egress:int
    depth:int
    delta18:int
    queue:int
    requested:int
    sums:tuple

    @property
    def residence_ns(self):
        # Only valid for residence times < 2**32 ns. Includes pipeline overhead.
        return (self.egress-self.ingress)&MASK32


def parse(frame):
    if len(frame)<42+PROBE.size or frame[12:15]!=b"\x08\x00\x45" or frame[23]!=17:
        raise ValueError("not a Case 2 IPv4 UDP frame")
    size=int.from_bytes(frame[16:18],"big")
    sport,dport,udp_len,checksum=struct.unpack_from("!HHHH",frame,34)
    if not (40001<=sport<=40010 and dport==443 and checksum==0 and
            size==len(frame)-14 and udp_len==size-20 and
            frame[26:34]==bytes.fromhex('c0000201c0000202')):
        raise ValueError("tuple/length mismatch")
    magic,mode,ident,trial,serial,ti,to,depth,dt,q,req,pad,*sums=PROBE.unpack_from(frame,42)
    if magic!=0x5132 or mode>=len(METHODS) or dt>=2**18 or depth>=2**19 or ident==0:
        raise ValueError("bad probe")
    if mode==1:
        p=plus.decode(frame[42+PROBE.size:])
        if not p.x or p.cat!=sport-40000 or plus.queue(p) not in (0,3):
            raise ValueError("bad PLUS")
    return Sample(METHODS[mode],sport-40000,trial,serial,ident,size,ti,to,depth,dt,q,req,tuple(sums))
