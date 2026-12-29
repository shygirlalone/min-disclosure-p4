#!/usr/bin/env python3
"""md_agent.py —— 服务器侧 agent（跑在 R7 上）

接收 min_disc 发来的 ctx_report（EtherType 0x5555，14B），
按三路等级决策，回发 action_label（EtherType 0x4444，24B），交换机收到后丢弃。

    sudo python3 md_agent.py --iface enp101s0f1
    sudo python3 md_agent.py --iface enp101s0f1 --expiry-ms 50 --q-th 2 --verbose

决策（可改）：
    path_level <= 8（越低越差） -> PORT_REDIRECT，egress_port=--redirect-port
    queue_level >= q_th        -> PRIORITY_SET，priority=3（高）
    load_level  >= l_th        -> PRIORITY_SET，priority=1
    其它                        -> NOOP（priority=0）

字段布局严格按 proto/constants.py（14B / 24B），CRC 填 0（P4 侧不校验）。
"""
import argparse
import json
import select
import time
import socket
import struct
import sys
import time
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import md_contract, md_policy
from proto import ActionLabel, CtxReport, ProtoError, ms_to_ticks as protocol_ms_to_ticks
from proto.constants import (
    CTX_REPORT_LEN, FLOW_ID_WILDCARD, FUNC_MEASURE, FUNC_NOOP,
    FUNC_PORT_REDIRECT, FUNC_PRIORITY_SET, MSG_ACTION_LABEL, MSG_LABEL_REVOKE,
    TYPE_ACTION_LABEL, TYPE_CTX_REPORT,
)


def ms_to_ticks(ms: float) -> int:
    # ★ ingress 只接受 0..0x7FFF；0xFFFF = 永不过期，0x8000..0xFFFE 全判非法
    return max(1, min(0x7FFF, protocol_ms_to_ticks(ms)))


def decode_report(data: bytes) -> dict:
    return CtxReport.decode(data, strict=False).to_dict()


def encode_label(flow_id: int, function_id: int, context_id: int,
                 action_id: int = 0, priority: int = 0,
                 egress_port: int = 0, expiry: int = 0,
                 sequence: int = 0, msg_type: int = MSG_ACTION_LABEL, validity_id=0) -> bytes:
    return ActionLabel(
        flow_id=flow_id, function_id=function_id, context_id=context_id,
        action_id=action_id, priority=priority, egress_port=egress_port,
        expiry=expiry, sequence=sequence, msg_type=msg_type, validity_id=validity_id,
    ).encode(compute_crc=False)


def decide(rep: dict, q_th: int, l_th: int, redirect_port: int = 172) -> tuple:
    """(function_id, action_id, priority, egress_port)

    ★ path_level = path_avail（控制面写的“路径可用等级”，**越大越好**，15 = 最好）。
      所以劣化是 `<= 8`，不是 `>= 8`。
    ★ redirect_port 是 Tofino 的 **dev port**，不是前面板口编号：
      实验室里 5/0 = 164、6/0 = 172。默认 172（6/0）。
    """
    if rep["path_level"] <= 8:
        return (FUNC_PORT_REDIRECT, 0, 0, redirect_port)
    if rep["queue_level"] >= q_th:
        return (FUNC_PRIORITY_SET, 0, 3, 0)
    if rep["load_level"] >= l_th:
        return (FUNC_PRIORITY_SET, 0, 1, 0)
    return (FUNC_NOOP, 0, 0, 0)


def make_limits(grant):
    """合同里的可选约束：有效期 / 配额 / 更新频率。"""
    if not grant or not any(grant.get(field) for field in ("validity_s", "quota", "update_rate")):
        return None
    now = time.monotonic()
    return {
        "deadline": now + grant["validity_s"] if grant.get("validity_s") else None,
        "quota": int(grant.get("quota", 0) or 0),
        "rate": float(grant.get("update_rate", 0) or 0),
        "sent": 0,
        "win_start": now,
        "win_count": 0,
    }


def limits_block(lim):
    """返回 None 表示放行；否则返回被拦原因。"""
    if lim is None:
        return None
    now = time.monotonic()
    if lim["deadline"] is not None and now > lim["deadline"]:
        return "expired"
    if lim["quota"] and lim["sent"] >= lim["quota"]:
        return "quota"
    if lim["rate"]:
        if now - lim["win_start"] >= 1.0:
            lim["win_start"] = now
            lim["win_count"] = 0
        if lim["win_count"] >= lim["rate"]:
            return "rate"
    return None


def limits_consume(lim):
    if lim is None:
        return
    lim["sent"] += 1
    lim["win_count"] += 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", default="enp101s0f1")
    ap.add_argument("--expiry-ms", type=float, default=50.0)
    ap.add_argument("--q-th", type=int, default=2, help="队列等级阈值（0..15）")
    ap.add_argument("--l-th", type=int, default=3)
    ap.add_argument("--redirect-port", type=int, default=172,
                    help="PORT_REDIRECT 的目标 dev port（6/0=172；不是前面板口编号）")
    ap.add_argument("--max-labels", type=int, default=0, help="0 = 不限")
    ap.add_argument("--mode", choices=["priority", "measure"], default="priority",
                    help="priority=按等级下发 qid；measure=下发 MEASURE（flow 1-5 进 sketch0，6-10 进 sketch1）")
    ap.add_argument("--no-revoke", action="store_true",
                    help="不先发 REVOKE（默认会发：收到上报先清缓存，再下发新动作）")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--contract", help="收到的 Week3 授权 JSON")
    ap.add_argument("--demand", help="Week4 每流私有需求 JSON，运行中可更新")
    ap.add_argument("--events", help="追加接收和动作事件到本地 JSONL")
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--selective", action="store_true")
    modes.add_argument("--full-state", action="store_true",
                       help="network-side controller reading the full private JSON snapshot")
    modes.add_argument("--periodic-ms", type=float, default=0)
    ap.add_argument("--poll-ms", type=float, default=10)
    args = ap.parse_args()
    if args.periodic_ms and not (args.demand and 0 < args.periodic_ms < args.expiry_ms <= 2000):
        ap.error("--periodic-ms requires --demand and 0 < period < expiry-ms <= 2000")
    if (args.selective or args.full_state) and not (args.demand and 0 < args.poll_ms < args.expiry_ms <= 2000):
        ap.error("--selective requires --demand and 0 < poll-ms < expiry-ms <= 2000")
    if args.demand and (args.mode != "priority" or not args.contract):
        ap.error("--demand requires --mode priority and --contract")
    try:
        grant = md_contract.load(args.contract) if args.contract else None
        demands = (md_policy.parse_snapshot(Path(args.demand).read_bytes(), allow_finished=True)
                   if args.selective or args.full_state or args.periodic_ms
                   else md_policy.load(args.demand) if args.demand else {})
    except (ValueError, OSError) as exc:
        ap.error(str(exc))

    if not 0 <= args.redirect_port <= 255:
        ap.error("--redirect-port 必须在 0..255（标签的 egress_port 是 8 位）")

    sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
    sock.bind((args.iface, 0))
    source_mac = sock.getsockname()[4]
    if grant is not None and source_mac.hex() != grant["server_mac"].replace(":", "").lower():
        ap.error("接口 MAC 与合同 server_mac 不一致")
    print(f"[agent] listening on {args.iface}, expiry={args.expiry_ms}ms "
          f"(q_th={args.q_th}, l_th={args.l_th})")

    with sock:
        if args.events:
            with open(args.events, "a", encoding="utf-8") as events:
                return run(sock, source_mac, grant, demands, args, events)
        return run(sock, source_mac, grant, demands, args)


def run(sock, source_mac, grant, demands, args, events=None):
    limits = make_limits(grant)
    full = getattr(args,"full_state",False)
    selective = getattr(args,"selective",False) or full
    period = getattr(args,"periodic_ms",0)/1000
    active, sequence = {}, {}

    def record(kind, report, **extra):
        if events is not None:
            events.write(json.dumps(dict(event=kind, report=report, **extra)) + "\n")
            events.flush()

    def send_action(report, addresses, trigger):
        flow = str(report["flow_id"])
        if args.demand:
            action = md_policy.decide(report, demands[flow]) if flow in demands else (FUNC_NOOP, 0, 0, 0)
        elif args.mode == "measure":
            action = (FUNC_MEASURE, int(report["flow_id"] > 5), 0, 0)
        else:
            action = decide(report, args.q_th, args.l_th, args.redirect_port)
        fn, act, pri, port = action
        allowed = grant["flows"].get(flow, []) if grant is not None else None
        if allowed == [] or (allowed is not None and list(action) not in allowed and not args.demand):
            record("blocked", report, trigger=trigger, action=action)
            return 0

        code = 0
        if selective and not full and flow in demands:
            cached = active.get(flow)
            if cached and cached[3] == demands[flow] and md_policy.covers(cached[1],report):
                code = cached[1]
            else:
                code = md_policy.validity(report, demands[flow])
        now = time.monotonic() if selective else 0
        if selective and flow in active:
            previous, validity, renew_at, _ = active[flow]
            if (now < renew_at and previous == action and code == validity
                    and (md_policy.covers(code, report) or (not code and trigger=="demand"))):
                if trigger == "network":
                    record("reused",report,validity_id=code)
                return 0
        block = limits_block(limits)
        if block is not None and not (selective or period):
            record("blocked", report, trigger=trigger, action=action, reason=block)
            if args.verbose:
                print("[agent] limit hit ({}), flow={}".format(block, flow), flush=True)
            return 0

        clear_only = args.demand and (fn == FUNC_NOOP or list(action) not in allowed)
        eth = addresses[6:12] + (source_mac if grant is not None else addresses[:6])
        eth += struct.pack("!H", TYPE_ACTION_LABEL)
        if selective or period:
            if block:
                record("blocked", report, reason=block)
                clear_only = True
            if clear_only and flow not in active and trigger == "demand":
                return 0
            sequence[flow] = sequence.get(flow,0)+1
        if clear_only or (not selective and not period and not args.no_revoke):
            revoke = encode_label(flow_id=report["flow_id"], function_id=FUNC_NOOP,
                                  context_id=report["context_id"], msg_type=MSG_LABEL_REVOKE,
                                  sequence=sequence.get(flow,0))
            sock.send(eth + revoke)
            active.pop(flow,None)
        if clear_only:
            record("revoked", report, trigger=trigger, action=action)
            return 0
        expiry = ms_to_ticks(args.expiry_ms)
        label = encode_label(
            flow_id=report["flow_id"], function_id=fn, context_id=report["context_id"],
            action_id=act, priority=pri, egress_port=port, expiry=expiry,
            sequence=sequence.get(flow,report["pkt_seq"]), validity_id=code,
        )
        sock.send(eth + label)
        if selective:
            active[flow] = (action,code,now+(args.expiry_ms-args.poll_ms)/1000,dict(demands[flow]))
            record("range_sent", report, validity_id=code, sequence=sequence[flow])
        limits_consume(limits)
        record("label_sent", report, trigger=trigger, action=action)
        if args.verbose:
            print("flow={:#06x} ctx={} trigger={} -> func={} pri={} port={}".format(
                report["flow_id"], report["context_id"], trigger, fn, pri, port), flush=True)
        return 1

    reports = {}
    next_poll = time.monotonic()
    n_labels = 0
    while not args.max_labels or n_labels < args.max_labels:
        deadline = limits["deadline"] if limits is not None else None
        if deadline is not None and time.monotonic() >= deadline:
            print("[agent] contract expired, stop sending")
            return 0
        if args.demand:
            if time.monotonic() >= next_poll:
                now = time.monotonic()
                if period:
                    next_poll += (int((now-next_poll)/period)+1)*period
                else:
                    next_poll = now + (args.poll_ms/1000 if selective else 0.25)
                try:
                    updated = (md_policy.parse_snapshot(Path(args.demand).read_bytes(), allow_finished=True)
                               if selective or period else md_policy.load(args.demand))
                except (OSError, ValueError) as exc:
                    print("[agent] demand unchanged:", exc, file=sys.stderr)
                else:
                    previous, demands = demands, updated
                    for flow, (report, addresses) in reports.items():
                        if period or selective or previous.get(flow) != demands.get(flow):
                            n_labels += send_action(report, addresses, "timer" if period else "demand")
                            if args.max_labels and n_labels >= args.max_labels:
                                return 0
            if not select.select([sock], [], [], max(0, next_poll - time.monotonic()))[0]:
                continue

        frame, _addr = sock.recvfrom(65535)
        if len(frame) < 14 + CTX_REPORT_LEN or struct.unpack("!H", frame[12:14])[0] != TYPE_CTX_REPORT:
            continue
        try:
            report = decode_report(frame[14:14 + CTX_REPORT_LEN])
        except ProtoError as exc:
            print("[agent] report decode failed:", exc, file=sys.stderr)
            continue
        record("report_received", report)
        if report["flow_id"] == FLOW_ID_WILDCARD:
            continue
        if args.demand and str(report["flow_id"]) in grant["flows"]:
            old = reports.get(str(report["flow_id"]))
            if (selective or period) and old and not (0 < (report["context_id"]-old[0]["context_id"])%2**32 < 2**31):
                record("stale_report",report)
                continue
            reports[str(report["flow_id"])] = (report, frame[:12])
        if not period:
            n_labels += send_action(report, frame[:12], "network")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[agent] stopped")
