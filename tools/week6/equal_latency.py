"""Run one cold-start task build on an isolated timestamp-enabled R4 link."""

import argparse
import csv
from pathlib import Path
import select
import socket
import struct
import sys
import time

from measure_latency import (PERIOD_NS, RAW_HARDWARE, RX_HARDWARE, SAMPLES,
                             SO_TIMESTAMPING, TX_HARDWARE, WARMUP, sample)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "week5/equal_v1_compiled"))
import replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("cms", "queue"))
    parser.add_argument("method", choices=replay.METHODS)
    args = parser.parse_args()
    task, method = args.task, args.method
    reference = replay.Reference(task, method)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("serial", "tx_ns", "rx_ns", "ingress", "egress", "requested", "qid"))
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as sock:
        sock.bind(("enp101s0f1", 3))
        mac = sock.getsockname()[4]
        replay.ETH = mac + replay.ETH[6:]
        sock.setsockopt(socket.SOL_SOCKET, SO_TIMESTAMPING, TX_HARDWARE | RX_HARDWARE | RAW_HARDWARE)
        poll = select.poll()
        poll.register(sock, select.POLLIN | select.POLLERR)
        value = replay.limit[task]
        for serial in range(WARMUP + SAMPLES):
            if serial in (0, 20, 80, WARMUP):
                value = replay.limit[task] if serial in (20, WARMUP) else 0
                if method in replay.ET:
                    command = replay.label(task, method, 1, value, serial)
                    reference.receive(command, 0)
                    sample(sock, poll, command)
                start = time.monotonic_ns() - serial * PERIOD_NS
            packet = replay.packet(task, method, 0, 1, value, serial, serial % 255 + 1, 242)
            expected = reference.receive(packet, 0)
            observed = []

            def match(data):
                if data[:50] != packet[:50]:
                    return False
                probe = replay.PROBE.unpack_from(data, 42)
                if (probe[9], probe[10]) != (expected["qid"], expected["requested"]):
                    raise ValueError(f"action mismatch at {serial}: {probe}")
                if task == "cms" and list(struct.unpack_from("!3I", data, 82)) != expected["old"]:
                    raise ValueError(f"CMS counter mismatch at {serial}")
                if method == "sidekick" and list(probe[-3:]) != expected["prior"]:
                    raise ValueError(f"summary mismatch at {serial}")
                end = 94 if task == "cms" else 82
                if data[end:] != packet[end:]:
                    raise ValueError(f"payload mismatch at {serial}")
                observed[:] = [probe[5], probe[6], probe[10], probe[9]]
                return True

            delay = start + (serial + 1) * PERIOD_NS - time.monotonic_ns()
            if delay > 0:
                time.sleep(delay / 1e9)
            tx, rx = sample(sock, poll, packet, match)
            writer.writerow((serial, tx, rx, *observed))


if __name__ == "__main__":
    main()
