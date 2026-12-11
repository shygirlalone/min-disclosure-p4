"""Week3 static contract and one-shot UDP delivery for the lab."""

import argparse
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import socket
import sys
import time

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proto.constants import FUNC_MEASURE, FUNC_NOOP, FUNC_PORT_REDIRECT, FUNC_PRIORITY_SET


REQUIRED_KEYS = {"server_mac", "ingress_port", "flows"}
OPTIONAL_KEYS = {"validity_s", "quota", "update_rate"}


def validate(grant):
    if not isinstance(grant, dict) or not REQUIRED_KEYS <= set(grant):
        raise ValueError("expected server_mac, ingress_port and flows")
    unknown = set(grant) - REQUIRED_KEYS - OPTIONAL_KEYS
    if unknown:
        raise ValueError("unknown contract keys: {}".format(sorted(unknown)))
    if "validity_s" in grant:
        v = grant["validity_s"]
        if type(v) is not int or v < 0:
            raise ValueError("validity_s must be a non-negative int")
    if "quota" in grant:
        q = grant["quota"]
        if type(q) is not int or q < 0:
            raise ValueError("quota must be a non-negative int")
    if "update_rate" in grant:
        r = grant["update_rate"]
        if type(r) not in (int, float) or r < 0:
            raise ValueError("update_rate must be a non-negative number")
    mac = grant["server_mac"]
    if not isinstance(mac, str) or not re.fullmatch(r"[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}", mac):
        raise ValueError("invalid server MAC")
    port = grant["ingress_port"]
    if type(port) is not int or not 0 <= port <= 511:
        raise ValueError("invalid ingress dev port")
    flows = grant["flows"]
    if not isinstance(flows, dict) or not flows:
        raise ValueError("flows must map registered flow IDs to action lists")
    entries = 0
    for flow, actions in flows.items():
        if flow not in {str(i) for i in range(1, 16)}:
            raise ValueError("flow ID must be in 1..15")
        if not isinstance(actions, list) or not actions:
            raise ValueError("each flow must allow at least one action")
        seen = set()
        for action in actions:
            if (not isinstance(action, list) or len(action) != 4
                    or any(type(value) is not int for value in action)):
                raise ValueError("action must be [function_id, action_id, priority, egress_port]")
            function, action_id, priority, egress = action
            if not (
                action == [FUNC_NOOP, 0, 0, 0]
                or function == FUNC_PRIORITY_SET and action_id == egress == 0 and 0 <= priority <= 7
                or function == FUNC_PORT_REDIRECT and action_id == priority == 0 and 0 <= egress <= 255
                or function == FUNC_MEASURE and action_id in (0, 1) and priority == egress == 0
            ):
                raise ValueError("unsupported or invalid action")
            if tuple(action) in seen:
                raise ValueError("duplicate action")
            seen.add(tuple(action))
        entries += len(actions) + 1  # one REVOKE entry per flow
    if entries > 256:
        raise ValueError("contract exceeds 256 switch entries")
    return grant


def load(path):
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))


def load_policy(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    servers = data.get("servers")
    if not isinstance(servers, dict) or not servers:
        raise ValueError("policy must contain a non-empty servers map")
    return servers


def build_grant(policy_entry, request):
    """按策略裁剪请求：只保留允许的功能、且优先级不超过上限。"""
    funcs = set(policy_entry.get("functions", []))
    pri_max = int(policy_entry.get("max_priority", 7))
    flows = {}
    for flow, actions in request["flows"].items():
        kept = []
        for fn, act, pri, egress in actions:
            if fn not in funcs:
                continue
            if fn == FUNC_PRIORITY_SET and pri > pri_max:
                continue
            kept.append([fn, act, pri, egress])
        if kept:
            flows[flow] = kept
    if not flows:
        raise ValueError("request has no action allowed by policy")
    grant = {
        "server_mac": request["server_mac"],
        "ingress_port": policy_entry["ingress_port"],
        "flows": flows,
    }
    for key in ("validity_s", "quota", "update_rate"):
        if key in policy_entry:
            grant[key] = policy_entry[key]
    return validate(grant)


def serve(policy_path, bind_ip, port, timeout=300):
    servers = load_policy(policy_path)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((bind_ip, port))
        sock.settimeout(timeout)
        print("policy server on {}:{}".format(bind_ip, port), flush=True)
        while True:
            payload, peer = sock.recvfrom(65535)
            try:
                request = validate_loose(json.loads(payload.decode("utf-8")))
                entry = servers.get(request["server_mac"].lower()) or servers.get(request["server_mac"])
                if entry is None:
                    raise ValueError("server not in policy")
                grant = build_grant(entry, request)
            except (ValueError, KeyError, json.JSONDecodeError) as exc:
                print("reject {}: {}".format(peer[0], exc), flush=True)
                continue
            sock.sendto(json.dumps(grant).encode("utf-8"), peer)
            print("grant -> {} ({} flows)".format(peer[0], len(grant["flows"])), flush=True)


def validate_loose(req):
    """请求只要求 server_mac/flows，ingress_port 由策略决定。"""
    if not isinstance(req, dict) or "server_mac" not in req or "flows" not in req:
        raise ValueError("request needs server_mac and flows")
    return req


def request_grant(request_path, controller_ip, port, out_path, timeout=10):
    request = validate_loose(json.loads(Path(request_path).read_text(encoding="utf-8")))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(json.dumps(request).encode("utf-8"), (controller_ip, port))
        payload, peer = sock.recvfrom(65535)
        grant = validate(json.loads(payload.decode("utf-8")))
        Path(out_path).write_text(json.dumps(grant, indent=2) + "\n", encoding="utf-8")
        print("grant received from {} -> {}".format(peer[0], out_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    req = commands.add_parser("request")
    req.add_argument("request")
    req.add_argument("grant")
    req.add_argument("--controller-ip", required=True, type=ipaddress.IPv4Address)
    serve_p = commands.add_parser("serve")
    serve_p.add_argument("policy")
    serve_p.add_argument("--bind-ip", required=True, type=ipaddress.IPv4Address)
    send = commands.add_parser("send")
    send.add_argument("grant")
    send.add_argument("--server-ip", required=True, type=ipaddress.IPv4Address)
    send.add_argument("--receipt", help="等待服务器落盘回执并保存到指定 JSON")
    receive = commands.add_parser("receive")
    receive.add_argument("grant")
    receive.add_argument("--controller-ip", required=True, type=ipaddress.IPv4Address)
    receive.add_argument("--bind-ip", required=True, type=ipaddress.IPv4Address)
    for command in (send, receive, req, serve_p):
        command.add_argument("--port", type=int, default=45555)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be in 1..65535")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            if args.command == "request":
                request_grant(args.request, str(args.controller_ip), args.port, args.grant)
            elif args.command == "serve":
                serve(args.policy, str(args.bind_ip), args.port)
            elif args.command == "send":
                payload = json.dumps(load(args.grant)).encode("utf-8")
                target = (str(args.server_ip), args.port)
                if args.receipt:
                    sock.connect(target)
                    sock.settimeout(5)
                    sock.send(payload)
                    expected = hashlib.sha256(payload).hexdigest()
                    receipt = json.loads(sock.recv(4096).decode("utf-8"))
                    if receipt != {"status": "stored", "sha256": expected}:
                        raise ValueError("invalid grant receipt")
                    Path(args.receipt).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
                    print("Grant receipt stored from {}".format(args.server_ip))
                else:
                    sock.sendto(payload, target)
                print("Grant sent to {}".format(args.server_ip))
            else:
                sock.bind((str(args.bind_ip), args.port))
                deadline = time.monotonic() + 30
                print("Waiting for grant on {}:{}".format(args.bind_ip, args.port), flush=True)
                while True:
                    sock.settimeout(max(0.001, deadline - time.monotonic()))
                    payload, peer = sock.recvfrom(65535)
                    if peer[0] == str(args.controller_ip):
                        break
                    if time.monotonic() >= deadline:
                        raise TimeoutError("no grant from controller")
                grant = validate(json.loads(payload.decode("utf-8")))
                Path(args.grant).write_text(json.dumps(grant, indent=2) + "\n", encoding="utf-8")
                receipt = {"status": "stored", "sha256": hashlib.sha256(payload).hexdigest()}
                sock.sendto(json.dumps(receipt).encode("utf-8"), peer)
                print("Grant received from {}".format(peer[0]))
    except (ValueError, OSError) as exc:
        parser.exit(1, "contract: {}\n".format(exc))


if __name__ == "__main__":
    main()
