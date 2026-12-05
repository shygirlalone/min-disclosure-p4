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
import socket
import struct
import sys
import time
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import md_contract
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
                 sequence: int = 0, msg_type: int = MSG_ACTION_LABEL) -> bytes:
    return ActionLabel(
        flow_id=flow_id, function_id=function_id, context_id=context_id,
        action_id=action_id, priority=priority, egress_port=egress_port,
        expiry=expiry, sequence=sequence, msg_type=msg_type,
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
    if not grant:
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
    args = ap.parse_args()
    try:
        grant = md_contract.load(args.contract) if args.contract else None
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    limits = make_limits(grant)

    if not 0 <= args.redirect_port <= 255:
        ap.error("--redirect-port 必须在 0..255（标签的 egress_port 是 8 位）")

    sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
    sock.bind((args.iface, 0))
    source_mac = sock.getsockname()[4]
    if grant is not None and source_mac.hex() != grant["server_mac"].replace(":", "").lower():
        ap.error("接口 MAC 与合同 server_mac 不一致")
    print(f"[agent] listening on {args.iface}, expiry={args.expiry_ms}ms "
          f"(q_th={args.q_th}, l_th={args.l_th})")

    n_rep = n_lbl = 0
    while True:
        frame, _addr = sock.recvfrom(65535)
        if len(frame) < 14 + CTX_REPORT_LEN:
            continue
        if struct.unpack("!H", frame[12:14])[0] != TYPE_CTX_REPORT:
            continue

        try:
            rep = decode_report(frame[14:14 + CTX_REPORT_LEN])
        except ProtoError as ex:
            print("[agent] 解码失败:", repr(ex))
            continue

        # ★ 0xFFFF 是未登记流的 sentinel，也是协议里的通配值。
        #   P4 对未登记包默认 flow_id=0xFFFF、slot=0；如果这里回发
        #   flow_id=0xFFFF 的标签，它会落进 slot 0 并匹配所有未登记流。
        #   简单实验里直接跳过，不为未登记流签发任何标签。
        if rep["flow_id"] == FLOW_ID_WILDCARD:
            if args.verbose:
                print("[agent] skip unregistered flow_id=0xFFFF")
            continue

        n_rep += 1
        if args.mode == "measure":
            # Case study 1：服务器直接指定 5+5 分桶（对比方案做不到这件事）
            fn = FUNC_MEASURE
            act = 0 if rep["flow_id"] <= 5 else 1
            pri, port = 0, 0
        else:
            fn, act, pri, port = decide(rep, args.q_th, args.l_th,
                                        args.redirect_port)
        if grant is not None:
            allowed = grant["flows"].get(str(rep["flow_id"]), [])
            if [fn, act, pri, port] not in allowed:
                if args.verbose:
                    print("[agent] skip action outside contract for flow", rep["flow_id"])
                continue

        block = limits_block(limits)
        if block is not None:
            if args.verbose:
                print("[agent] limit hit ({}), flow={}".format(block, rep["flow_id"]))
            if block == "expired":
                print("[agent] contract expired, stop sending")
                return 0
            continue
        expiry = ms_to_ticks(args.expiry_ms)

        dst_mac = frame[6:12]      # 交换机口 MAC（上报帧的源）
        src_mac = source_mac if grant is not None else frame[0:6]
        eth = dst_mac + src_mac + struct.pack("!H", TYPE_ACTION_LABEL)

        # ★ 任务书 week1：context 变了，先让交换机清空动作缓存、只做正常转发，
        #   直到新标签到达。用协议里现成的 REVOKE（msg_type=2）实现，不占 stage。
        if not args.no_revoke:
            revoke = encode_label(flow_id=rep["flow_id"], function_id=FUNC_NOOP,
                                  context_id=rep["context_id"],
                                  msg_type=MSG_LABEL_REVOKE)
            sock.send(eth + revoke)

        label = encode_label(
            flow_id=rep["flow_id"], function_id=fn, context_id=rep["context_id"],
            action_id=act, priority=pri, egress_port=port, expiry=expiry,
            sequence=rep["pkt_seq"],
        )
        sock.send(eth + label)
        limits_consume(limits)
        n_lbl += 1

        if args.verbose or n_rep % 20 == 1:
            print(f"[{n_rep:6d}] flow={rep['flow_id']:#06x} ctx={rep['context_id']} "
                  f"lv(q={rep['queue_level']} l={rep['load_level']} p={rep['path_level']}) "
                  f"seq={rep['pkt_seq']} -> func={fn} pri={pri} port={port} expiry={expiry}ticks")

        if args.max_labels and n_rep >= args.max_labels:
            print(f"[agent] 已发 {n_lbl} 个标签，退出")
            return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[agent] stopped")
