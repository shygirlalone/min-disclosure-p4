"""Measure a loaded Week5 P4 prototype with Linux NIC hardware timestamps."""

import argparse
import csv
import select
import socket
import struct
import sys
import time


FRAME_SIZE = 256  # Ethernet frame excluding FCS.
PERIOD_NS = 2_000_000
WARMUP = 100
SAMPLES = 1000
SO_TIMESTAMPING = 37  # Linux 64-bit ABI.
TX_HARDWARE, RX_HARDWARE, RAW_HARDWARE = 1, 4, 64
PACKET_OUTGOING = 4
COOKIE = b"week6-HW"


def internet_checksum(data):
    words = sum(struct.unpack(f"!{len(data) // 2}H", data))
    words = (words & 0xFFFF) + (words >> 16)
    return (~((words & 0xFFFF) + (words >> 16))) & 0xFFFF


def min_disc_frame(mac, seq):
    src, dst = 0xC0000201, 0xC0000202
    tcp_len = FRAME_SIZE - 14 - 20
    payload = bytes(tcp_len - 20 - len(COOKIE) - 4) + COOKIE + struct.pack("!I", seq)
    tcp = struct.pack("!HHIIBBHHH", 40001, 443, seq, 1, 0x50, 0x10, 4096, 0, 0)
    pseudo = struct.pack("!IIBBH", src, dst, 0, 6, tcp_len)
    tcp = tcp[:16] + struct.pack("!H", internet_checksum(pseudo + tcp + payload)) + tcp[18:]
    ip = struct.pack("!BBHHHBBHII", 0x45, 0, tcp_len + 20, seq, 0, 64, 6, 0, src, dst)
    ip = ip[:10] + struct.pack("!H", internet_checksum(ip)) + ip[12:]
    return mac + mac + b"\x08\x00" + ip + tcp + payload


def frame(baseline, mac, seq):
    if baseline == "min_disc":
        return min_disc_frame(mac, seq)
    port = {"plus": 44444, "sidekick": 44445, "mazu": 443}[baseline]
    if baseline == "plus":
        payload = struct.pack("!IQII", 0xD8007FF0, 1, seq, 0)
    elif baseline == "sidekick":
        payload = struct.pack("!HBBHHIIII", 0x534B, 0, 1, (seq - 1) % 256 + 1,
                              seq, 0, 0, 0, 0)
    else:
        payload = b""
    udp_len = FRAME_SIZE - 14 - 20
    payload += bytes(udp_len - 8 - len(payload) - len(COOKIE) - 4)
    payload += COOKIE + struct.pack("!I", seq)
    ip = struct.pack("!BBHHHBBHII", 0x45, 0, udp_len + 20, seq, 0, 64, 17, 0,
                     0xC0000201, 0xC0000202)
    ip = ip[:10] + struct.pack("!H", internet_checksum(ip)) + ip[12:]
    return mac + mac + b"\x08\x00" + ip + struct.pack("!HHHH", 40001, port, udp_len, 0) + payload


def raw_timestamp(ancillary):
    for level, kind, value in ancillary:
        if level == socket.SOL_SOCKET and kind == SO_TIMESTAMPING:
            sec, nsec = struct.unpack("@6l", value)[4:]
            if sec or nsec:
                return sec * 1_000_000_000 + nsec
    return None


def sample(sock, poll, packet, match=None):
    sock.send(packet)
    tx_ns = rx_ns = None
    deadline = time.monotonic() + 0.2
    while tx_ns is None or rx_ns is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError(f"hardware timestamp timeout (TX={tx_ns}, RX={rx_ns})")
        for _, events in poll.poll(max(1, int(remaining * 1000))):
            if events & select.POLLERR:
                data, ancillary, _, _ = sock.recvmsg(2048, 512, socket.MSG_ERRQUEUE)
                if data.endswith(packet):
                    tx_ns = raw_timestamp(ancillary)
            if events & select.POLLIN:
                data, ancillary, _, address = sock.recvmsg(2048, 512)
                if address[2] != PACKET_OUTGOING and (data == packet if match is None else match(data)):
                    rx_ns = raw_timestamp(ancillary)
    if rx_ns <= tx_ns:
        raise RuntimeError("non-positive hardware timestamp difference")
    return tx_ns, rx_ns


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", choices=("plus", "sidekick", "mazu", "min_disc"))
    parser.add_argument("interface")
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("seq", "tx_hw_ns", "rx_hw_ns", "latency_ns"))
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as sock:
        sock.bind((args.interface, 3))
        mac = sock.getsockname()[4]
        sock.setsockopt(socket.SOL_SOCKET, SO_TIMESTAMPING, TX_HARDWARE | RX_HARDWARE | RAW_HARDWARE)
        poll = select.poll()
        poll.register(sock, select.POLLIN | select.POLLERR)
        start = time.monotonic_ns()
        for seq in range(1, WARMUP + SAMPLES + 1):
            packet = frame(args.baseline, mac, seq)
            remaining = start + seq * PERIOD_NS - time.monotonic_ns()
            if remaining > 0:
                time.sleep(remaining / 1_000_000_000)
            tx_ns, rx_ns = sample(sock, poll, packet)
            if seq > WARMUP:
                writer.writerow((seq, tx_ns, rx_ns, rx_ns - tx_ns))


if __name__ == "__main__":
    main()
