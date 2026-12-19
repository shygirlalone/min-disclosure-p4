"""R4 experiment source. Never carries a classification label on the wire."""
import argparse
import json
import os
import random
import socket
import struct
import time


def make_frame(mac, flow, length):
    # length is IPv4 total length. UDP checksum zero is valid for IPv4.
    if not (1 <= flow <= 10 and 46 <= length <= 1500):
        raise ValueError("invalid flow or size")
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, length, 0, 0x4000, 64, 17,
                     0, socket.inet_aton("192.0.2.1"), socket.inet_aton("192.0.2.2"))
    checksum = sum(struct.unpack("!10H", ip))
    while checksum >> 16:
        checksum = (checksum & 65535) + (checksum >> 16)
    udp = struct.pack("!4H", 40000+flow, 443, length-20, 0)
    return (mac + bytes.fromhex("0200000000010800") + ip[:10] +
            struct.pack("!H", checksum ^ 65535) + ip[12:] + udp + os.urandom(length-28))


def plan(seed, mode, size):
    rng = random.Random(seed)
    result = {}
    for f in range(1,11):
        pattern = "normal"
        if mode == "mixed" and f in (2,5,7,9):
            pattern = "alternating" if f in (2,7) else "large"
        elif mode == "drift":
            pattern = "new_normal"
        lengths = []
        for i in range(size):
            base = {"normal": 480, "new_normal": 700, "large": 1150,
                    "alternating": (160 if i%2 else 800)}[pattern]
            lengths.append(base + rng.randint(-38,38))
        result[f] = dict(pattern=pattern,lengths=lengths)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface",required=True)
    ap.add_argument("--seed",type=int,required=True)
    ap.add_argument("--mode",choices=["normal","mixed","drift"],required=True)
    ap.add_argument("--seconds",type=float,default=1)
    ap.add_argument("--packets",type=int,default=16)
    a = ap.parse_args()
    if not (0.1 <= a.seconds <= 180 and 16 <= a.packets <= 256):
        ap.error("unsupported window")
    flows = plan(a.seed,a.mode,a.packets)
    with socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3)) as sock:
        sock.bind((a.iface,0x0800))
        mac = sock.getsockname()[4]
        frames = [[make_frame(mac,f,flows[f]["lengths"][j]) for f in flows]
                  for j in range(a.packets)]
        start = time.monotonic()
        loop = []
        for j,group in enumerate(frames):
            time.sleep(max(0,start+j*a.seconds/a.packets-time.monotonic()))
            for pkt in group:
                t = time.monotonic_ns()
                sock.send(pkt)
                while True:
                    left = 2-(time.monotonic_ns()-t)/1e9
                    if left <= 0:
                        raise TimeoutError("no byte-identical packet returned")
                    sock.settimeout(left)
                    data,addr = sock.recvfrom(2048)
                    if addr[2]!=socket.PACKET_OUTGOING and data==pkt:
                        loop.append(time.monotonic_ns()-t)
                        break
        time.sleep(max(0,start+a.seconds-time.monotonic()))
        print(json.dumps(dict(flows=flows,loop_ns=loop,seconds=a.seconds,seed=a.seed,
                              elapsed=time.monotonic()-start,mode=a.mode)))


if __name__ == "__main__":
    main()
