"""Run with python -m unittest tools.test_week4 from the project root."""

from io import StringIO
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proto import ActionLabel, CtxReport
from proto.constants import (
    FUNC_NOOP, FUNC_PORT_REDIRECT, FUNC_PRIORITY_SET, MSG_LABEL_REVOKE,
)
from tools import md_agent, md_contract, md_policy


def demand(remaining_bytes=160000):
    return dict(remaining_bytes=remaining_bytes, deadline_ms=1, weight=1,
                loss_ratio=0, capacity_bps=1_000_000_000)


class Week4Test(unittest.TestCase):
    def test_contract_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.bind(("127.0.0.1", 0))
                port = str(probe.getsockname()[1])
            grant_path = Path(__file__).with_name("contract.example.json")
            command = [sys.executable, "-m", "tools.md_contract"]
            receiver = subprocess.Popen(
                command + ["receive", str(root / "received.json"), "--port", port,
                           "--bind-ip", "127.0.0.1", "--controller-ip", "127.0.0.1"],
                stdout=subprocess.PIPE, text=True,
            )
            with receiver:
                try:
                    self.assertIn("Waiting", receiver.stdout.readline())
                    subprocess.run(
                        command + ["send", str(grant_path), "--port", port,
                                   "--server-ip", "127.0.0.1", "--receipt", str(root / "receipt.json")],
                        check=True, timeout=8, capture_output=True,
                    )
                    self.assertEqual(receiver.wait(timeout=8), 0)
                finally:
                    if receiver.poll() is None:
                        receiver.kill()
                self.assertEqual(md_contract.load(root / "received.json"), md_contract.load(grant_path))
                self.assertEqual(json.loads((root / "receipt.json").read_text())["status"], "stored")

    def test_model_examples(self):
        report = dict(queue_level=0, load_level=0, path_level=15)
        self.assertEqual(md_policy.decide(report, demand()), (FUNC_NOOP, 0, 0, 0))
        report["path_level"] = 0
        self.assertEqual(md_policy.decide(report, demand()), (FUNC_PRIORITY_SET, 0, 3, 0))
        self.assertEqual(md_policy.decide(report, demand(55000)), (FUNC_PRIORITY_SET, 0, 1, 0))
        self.assertEqual(md_policy.decide(report, dict(demand(), backup_port=172)),
                         (FUNC_PORT_REDIRECT, 0, 0, 172))

    def test_network_and_demand_updates(self):
        mac = bytes.fromhex("020000000001")
        prefix = mac + bytes.fromhex("0200000000025555")
        frames = [
            prefix + CtxReport(flow_id=1, context_id=1, path_level=0, pkt_seq=4).encode(),
            prefix + CtxReport(flow_id=1, context_id=2, queue_level=15, path_level=0, pkt_seq=8).encode(),
        ]
        sent = []
        sock = SimpleNamespace(recvfrom=lambda _: (frames.pop(0), None), send=sent.append)
        args = SimpleNamespace(demand="demand.json", no_revoke=False, verbose=False,
                               max_labels=3, expiry_ms=1500)
        grant = {"flows": {"1": [[2, 0, pri, 0] for pri in (1, 3, 6)]}}
        events = StringIO()
        with patch.object(md_agent.time, "monotonic", side_effect=(0, 0, 0, 0, 0.1, 0.1, 0.3, 0.3)), \
                patch.object(md_agent.select, "select", return_value=([sock], [], [])), \
                patch.object(md_policy, "load", side_effect=({"1": demand()}, {"1": demand(27000)})):
            self.assertEqual(md_agent.run(sock, mac, grant, {"1": demand()}, args, events), 0)
        labels = [ActionLabel.decode(frame[14:], verify_crc=False) for frame in sent]
        self.assertEqual([label.msg_type for label in labels[::2]], [MSG_LABEL_REVOKE] * 3)
        self.assertEqual([(label.context_id, label.priority) for label in labels[1::2]],
                         [(1, 3), (2, 6), (2, 1)])
        records = [json.loads(line) for line in events.getvalue().splitlines()]
        self.assertEqual([r["trigger"] for r in records if r["event"] == "label_sent"],
                         ["network", "network", "demand"])


if __name__ == "__main__":
    unittest.main()
