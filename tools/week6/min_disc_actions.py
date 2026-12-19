"""Send an authorized test label followed by registered min_disc traffic."""

import argparse
import socket
import sys
import time

from proto.constants import (FUNC_NOOP, FUNC_PORT_REDIRECT, FUNC_PRIORITY_SET, MSG_ACTION_LABEL,
                             MSG_LABEL_REVOKE, TYPE_ACTION_LABEL)
from tools.md_agent import encode_label
from tools.week6.measure_latency import min_disc_frame


ACTIONS = {
    "q3": (FUNC_PRIORITY_SET, 3, 0, MSG_ACTION_LABEL),
    "q1": (FUNC_PRIORITY_SET, 1, 0, MSG_ACTION_LABEL),
    "redirect": (FUNC_PORT_REDIRECT, 0, 172, MSG_ACTION_LABEL),
    "revoke": (FUNC_NOOP, 0, 0, MSG_LABEL_REVOKE),
}


def label_for(action):
    function, priority, port, message = ACTIONS[action]
    return encode_label(1, function, 0, priority=priority, egress_port=port,
                        expiry=0xffff, msg_type=message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface")
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("--count", type=int, default=0)
    args = parser.parse_args()
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as sock:
        sock.bind((args.interface, 3))
        mac = sock.getsockname()[4]
        frame = mac + mac + TYPE_ACTION_LABEL.to_bytes(2, "big") + label_for(args.action)
        sock.send(frame.ljust(60, b"\0"))
        time.sleep(0.05)
        for sequence in range(1, args.count + 1):
            sock.send(min_disc_frame(mac, sequence))
            time.sleep(0.002)
    sys.stdout.write(f"{args.action}: sent one control frame and {args.count} TCP frames\n")


if __name__ == "__main__":
    main()
