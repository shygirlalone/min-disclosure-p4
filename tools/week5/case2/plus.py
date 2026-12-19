"""PLUS lab profile. No third-party installation required."""
import argparse
import json
import socket
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
import pluspacket as wire

PORT = 44444
PCF = 0x42


def encode(cat, psn, pse=0, priority=None, payload=b""):
    if not (1 <= cat <= 10 and 1 <= psn <= 0xffffffff and 0 <= pse <= 0xffffffff):
        raise ValueError("invalid CAT/PSN/PSE for this experiment")
    args = (False, False, False, cat, psn, pse)
    if priority is None:
        packet = wire.new_basic_packet(*args, payload)
    else:
        if not 0 <= priority <= 7:
            raise ValueError("priority must be 0..7")
        packet = wire.new_extended_packet(*args, PCF, wire.PCF_INTEGRITY_FULL,
                                          bytes([priority]), payload)
    return bytes(packet.to_bytes())


def decode(raw):
    p = wire.parse_packet(raw)
    if not 1 <= p.cat <= 10 or not p.psn:
        raise ValueError("unregistered CAT or zero PSN")
    if p.x and (p.pcf_type != PCF or p.pcf_len != 1 or
                p.pcf_integrity != 3 or p.pcf_value[0] > 7):
        raise ValueError("unsupported experimental PCF")
    return p


def queue(p):
    return p.pcf_value[0] if p.x else 0


class Observer:
    """One outstanding request per CAT, matching the switch snapshot model."""
    def __init__(self):
        self.pending = {}

    def observe(self, raw, now_ns):
        p = decode(raw)
        result = dict(cat=p.cat, psn=p.psn, pse=p.pse, qid=queue(p),
                      header_bytes=23 if p.x else 20, rtt_ns=None)
        if not p.pse:
            self.pending[p.cat] = (p.psn, now_ns)
        elif p.cat in self.pending:
            seq, start = self.pending[p.cat]
            if p.pse == seq and 0 <= now_ns - start < 2**32:
                result["rtt_ns"] = now_ns - start
                del self.pending[p.cat]
        return result


def frame(raw, mac):
    udp = struct.pack("!4H", 40000, PORT, len(raw)+8, 0) + raw
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, len(udp)+20, 0, 0x4000, 64, 17,
                     0, socket.inet_aton("192.0.2.1"), socket.inet_aton("192.0.2.2"))
    total = sum(struct.unpack("!10H", ip))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return (mac + bytes.fromhex("0200000000010800") + ip[:10] +
            struct.pack("!H", total ^ 65535) + ip[12:] + udp)


def write_pcap(path, frames):
    with open(path, "wb") as out:
        out.write(struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1))
        for i, data in enumerate(frames):
            out.write(struct.pack("<IIII", i//1000000, i%1000000, len(data), len(data)))
            out.write(data)


def replay(path):
    """Classic little-endian Ethernet PCAP, untagged IPv4 without options."""
    obs = Observer()
    with open(path, "rb") as src:
        header = src.read(24)
        if len(header) != 24 or header[:4] != bytes.fromhex("d4c3b2a1") or header[20:] != struct.pack("<I", 1):
            raise ValueError("expected little-endian microsecond Ethernet PCAP")
        while True:
            record = src.read(16)
            if not record:
                return
            if len(record) != 16:
                raise ValueError("short pcap record")
            sec, usec, length, original = struct.unpack("<IIII", record)
            if length > 65535 or length != original:
                raise ValueError("oversize or truncated capture")
            data = src.read(length)
            if len(data) != length:
                raise ValueError("truncated frame")
            if (length < 42 or data[12:15] != bytes.fromhex("080045") or
                    data[23] != 17 or int.from_bytes(data[20:22], "big") & 0x3fff):
                continue
            port, size = struct.unpack("!HH", data[36:40])
            if port != PORT:
                continue
            if size < 28 or 34+size > length or int.from_bytes(data[16:18], "big") != size+20:
                raise ValueError("invalid PLUS datagram length")
            yield obs.observe(data[42:34+size], (sec*1000000+usec)*1000)


def roundtrip(sock, data, timeout):
    start = time.monotonic_ns()
    sock.send(data)
    while True:
        remaining = timeout - (time.monotonic_ns()-start)/1e9
        if remaining <= 0:
            raise TimeoutError("no matching returned frame")
        sock.settimeout(remaining)
        received, address = sock.recvfrom(65535)
        if address[2] != socket.PACKET_OUTGOING and received == data:
            return time.monotonic_ns()-start


def run(args, sock=None):
    mac = sock.getsockname()[4] if sock else bytes.fromhex("020000000002")
    obs = Observer()
    for n in range(args.count):
        cat = args.cat or n % 10 + 1
        seq = args.start + n*2
        for psn, pse in [(seq, 0), (seq+1, seq)]:
            size = args.size - 42 - (20 if args.priority is None else 23)
            raw = encode(cat, psn, pse, args.priority, bytes(size))
            data = frame(raw, mac)
            if args.pcap:
                yield data
            elif sock:
                elapsed = roundtrip(sock, data, args.timeout)
                print(json.dumps(dict(cat=cat, psn=psn, pse=pse,
                                      expected_qid=queue(decode(raw)), host_loop_ns=elapsed)))
            else:
                print(json.dumps(obs.observe(raw, (2*n+bool(pse))*100000)))


def main():
    parser = argparse.ArgumentParser(description="PLUS paired request/echo benchmark")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--iface", help="Linux AF_PACKET loopback, requires CAP_NET_RAW")
    mode.add_argument("--pcap", help="write Ethernet pcap instead of transmitting")
    mode.add_argument("--replay", help="analyze Ethernet pcap using capture timestamps")
    parser.add_argument("--count", type=int, default=10, help="number of pairs")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--cat", type=int, choices=range(1, 11))
    parser.add_argument("--priority", type=int, choices=range(8))
    parser.add_argument("--size", type=int, default=128, help="frame bytes without FCS")
    parser.add_argument("--timeout", type=float, default=1.0)
    args = parser.parse_args()
    if not (65 <= args.size <= 1514 and 0 < args.count and args.timeout > 0
            and 1 <= args.start and args.start+2*args.count-1 <= 0xffffffff):
        parser.error("invalid size, count, timeout or sequence range")
    if args.replay:
        for row in replay(args.replay):
            print(json.dumps(row))
    elif args.pcap:
        write_pcap(args.pcap, run(args))
    elif args.iface:
        with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as sock:
            sock.bind((args.iface, 0x0800))
            for _ in run(args, sock):
                pass
    else:
        print("Synthetic clock, 100000 ns spacing. Not measured latency.", file=sys.stderr)
        for _ in run(args):
            pass


if __name__ == "__main__":
    main()
