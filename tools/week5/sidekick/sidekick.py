"""TNA Sidekick lab. Snapshot deltas, t=2, distinct identifiers per flow/window."""
import argparse
import ctypes as C
import json
from pathlib import Path
import socket
import struct
import time

P = 4294967291
PORT = 44445
HDR = struct.Struct("!HBBHHIIII")
ZERO = (0, 0, 0, 0)
clock = time.monotonic_ns


def encode(ids):
    return (len(ids), sum(ids) % P, sum(x*x for x in ids) % P, ids[-1] if ids else 0)


def delta(start, end):
    values = tuple((end[i]-start[i]) & 0xffffffff for i in range(3))
    return values + (end[3] if values[0] else 0,)


def decode(sent, obs):
    """Newton identities, followed by evaluation on the sender log."""
    n, a, b, _ = encode(sent)
    k = n-obs[0]
    if k < 0:
        raise ValueError("more observations than sent")
    if k > 2:
        return None
    first, second = (a-obs[1]) % P, (b-obs[2]) % P
    product = ((first*first-second) * ((P+1)//2)) % P
    if k == 2:
        lost = [x for x in sent if (x*x-first*x+product) % P == 0]
    elif k == 1:
        lost = [x for x in sent if x == first]
    else:
        lost = []
    if encode(lost)[:3] != (k, first, second):
        raise ValueError("invalid power sums")
    return lost


class Rust:
    def __init__(self):
        self.call = C.CDLL(str(Path(__file__).resolve().parent / "rust_build/libsk.so")).sk_quack
        ptr = C.POINTER(C.c_uint32)
        self.call.argtypes = [ptr, C.c_size_t, ptr, ptr]
        self.call.restype = C.c_int32

    def run(self, ids, obs=None):
        args = (C.c_uint32 * len(ids))(*ids)
        quad = C.c_uint32 * 4
        result = quad()
        k = self.call(args, len(ids), None if obs is None else quad(*obs), result)
        if k == -1:
            return None
        if k < 0:
            raise ValueError("author decoder rejected snapshot")
        return list(result[:k])


def frame(raw, mac):
    udp = struct.pack("!4H", 40000, PORT, len(raw)+8, 0) + raw
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, len(udp)+20, 0, 0x4000, 64, 17,
                     0, socket.inet_aton("192.0.2.1"), socket.inet_aton("192.0.2.2"))
    total = sum(struct.unpack("!10H", ip))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return (mac + bytes.fromhex("0200000000010800") + ip[:10] +
            struct.pack("!H", total ^ 65535) + ip[12:] + udp)


class Wire:
    def __init__(self, sock):
        self.sock = sock
        self.mac = sock.getsockname()[4]
        self.times = []

    def exchange(self, flow, batch, ident=0):
        query = int(ident == 0)
        data = frame(HDR.pack(0x534b, query, flow, ident, batch, *ZERO) + bytes(62), self.mac)
        expected = data[:44] + bytes([2]) + data[45:50]
        start = clock()
        self.sock.send(data)
        while True:
            left = 2-(clock()-start)/1e9
            if left <= 0:
                raise TimeoutError("no matching reply")
            self.sock.settimeout(left)
            pkt, addr = self.sock.recvfrom(2048)
            if addr[2] == socket.PACKET_OUTGOING:
                continue
            if query and pkt[:50] == expected and pkt[66:] == data[66:]:
                return HDR.unpack_from(pkt, 42)[5:], clock()-start
            if not query and pkt == data:
                self.times.append(clock()-start)
                return None


def experiment(flow, batch, count, missing, reverse=False, wire=None, rust=None):
    if not (1 <= flow <= 10 and 1 <= count <= 256 and 1 <= batch <= 65535):
        raise ValueError("flow, batch or count out of range")
    sent = list(range(1, count+1))
    if len(set(missing)) != len(missing) or not set(missing).issubset(sent):
        raise ValueError("invalid loss list")
    seen = [x for x in sent if x not in missing]
    if reverse:
        seen.reverse()
    row = dict(flow=flow, batch=batch, count=count, withheld=sorted(missing), reverse=reverse,
               backend="wire" if wire else "offline", rust=bool(rust))
    if wire:
        wire.times.clear()
        before, _ = wire.exchange(flow, batch)
        for x in seen:
            wire.exchange(flow, batch, x)
        after, row["feedback_loop_ns"] = wire.exchange(flow, batch)
        obs = delta(before, after)
        row.update(before=before, after=after, data_loop_ns=wire.times.copy())
    else:
        obs = encode(seen)
    row["feedback"] = obs
    if rust:
        start = clock()
        lost = rust.run(sent, obs)
        row["rust_ffi_decode_ns"] = clock()-start
        if tuple(rust.run(seen)) != obs or lost != decode(sent, obs):
            raise RuntimeError("Rust/Python/hardware mismatch")
    else:
        lost = decode(sent, obs)
    if obs != encode(seen) or lost != (sorted(missing) if len(missing)<=2 else None):
        raise RuntimeError("unexpected observation or recovery")
    row["lost"] = lost
    row["status"] = "over_capacity" if lost is None else "decoded"
    if wire and lost:
        for x in lost:
            wire.exchange(flow, batch, x)
        final, _ = wire.exchange(flow, batch)
        row["after_repair"] = delta(before, final)
        if row["after_repair"] != encode(seen + lost):
            raise RuntimeError("retransmission not confirmed")
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface")
    ap.add_argument("--rust", action="store_true")
    ap.add_argument("--suite", action="store_true")
    ap.add_argument("--count", type=int, default=50)
    ap.add_argument("--flow", type=int, default=1)
    ap.add_argument("--loss", default="")
    ap.add_argument("--reverse", action="store_true")
    args = ap.parse_args()
    rust = Rust() if args.rust else None
    cases = [(args.flow, 1, args.count, [int(x) for x in args.loss.split(",") if x], args.reverse)]
    if args.suite:
        cases = [(f, f, 50, [], False) for f in range(1,11)]
        cases += [(1,11,50,[17],False),(2,12,50,[2,49],False),
                  (3,13,50,[],True),(4,14,50,[1,2,3],False),(5,15,256,[1,256],True)]
    sock = None
    try:
        if args.iface:
            sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
            sock.bind((args.iface,0x0800))
        wire = Wire(sock) if sock else None
        for case in cases:
            print(json.dumps(experiment(*case, wire=wire, rust=rust)),flush=True)
    finally:
        if sock:
            sock.close()


if __name__ == "__main__":
    main()
