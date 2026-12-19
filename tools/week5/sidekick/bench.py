"""Measure reply receipt to first retransmit submission, excluding check code."""
import argparse
import json
import socket
from sidekick import Rust, Wire, encode, delta, clock


class TimedSocket:
    def __init__(self, sock):
        self.sock = sock

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def recvfrom(self, size):
        data = self.sock.recvfrom(size)
        self.rx = clock()
        return data

    def send(self, data):
        n = self.sock.send(data)
        self.tx = clock()
        return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", required=True)
    ap.add_argument("--samples", type=int, default=100)
    args = ap.parse_args()
    if not 1 <= args.samples <= 1000:
        ap.error("samples must be 1..1000")
    rust = Rust()
    sent = list(range(1,51))
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as s:
        s.bind((args.iface,0x0800))
        timer = TimedSocket(s)
        wire = Wire(timer)
        for j in range(args.samples+5):
            flow = j%10+1
            batch = 100+j
            gap = 1+(17*j)%50
            observed = [x for x in sent if x!=gap]
            before, _ = wire.exchange(flow,batch)
            for x in observed:
                wire.exchange(flow,batch,x)
            after, feedback = wire.exchange(flow,batch)
            rx = timer.rx
            obs = delta(before,after)
            start = clock()
            lost = rust.run(sent,obs)
            decoded = clock()
            if not lost or len(lost)!=1 or lost[0] not in sent:
                raise RuntimeError("not a unique loss")
            wire.exchange(flow,batch,lost[0])
            submit = timer.tx
            final, _ = wire.exchange(flow,batch)
            if obs!=encode(observed) or lost!=[gap] or delta(before,final)!=encode(observed+lost):
                raise RuntimeError("repair mismatch")
            print(json.dumps(dict(batch=batch,flow=flow,warmup=j<5,missing=gap,lost=lost,
                feedback_loop_ns=feedback,ffi_decode_ns=decoded-start,
                rx_to_send_ns=submit-rx,before=before,after=after,final=final)))
            wire.times.clear()


if __name__=="__main__":
    main()
