"""Week4 implementation of the decision model in md/08."""

import json
import math
from pathlib import Path

from proto.constants import FUNC_NOOP, FUNC_PORT_REDIRECT, FUNC_PRIORITY_SET


def load(path):
    return parse_snapshot(Path(path).read_bytes())


def parse_snapshot(payload, *, allow_finished=False):
    demands = json.loads(payload.decode("utf-8"))
    if not isinstance(demands, dict):
        raise ValueError("demand must map flow IDs to settings")
    required = ("remaining_bytes", "deadline_ms", "weight", "loss_ratio", "capacity_bps")
    for flow, cfg in demands.items():
        if flow not in {str(i) for i in range(1, 16)} or not isinstance(cfg, dict):
            raise ValueError("invalid flow demand: {}".format(flow))
        if set(required) - set(cfg) or set(cfg) - set(required) - {"backup_port"}:
            raise ValueError("invalid demand fields for flow {}".format(flow))
        if any(type(cfg[key]) not in (int, float) or not math.isfinite(cfg[key]) for key in required):
            raise ValueError("demand values must be finite numbers")
        if (cfg["remaining_bytes"] < 0 or cfg["deadline_ms"] < 0 or cfg["capacity_bps"] <= 0
                or not 0 <= cfg["weight"] <= 1 or not 0 <= cfg["loss_ratio"] < 1):
            raise ValueError("demand values out of range")
        if not allow_finished and (not cfg["remaining_bytes"] or not cfg["deadline_ms"]):
            raise ValueError("demand values out of range")
        if "backup_port" in cfg and (type(cfg["backup_port"]) is not int
                                      or not 0 <= cfg["backup_port"] <= 255):
            raise ValueError("backup_port must be in 0..255")
    return {k:v for k,v in demands.items() if v["remaining_bytes"] and v["deadline_ms"]}


def evaluate(report, demand):
    """返回完整中间量，便于自检/审计；decide() 只是取其中的 action。

    字段：
      available   可用路径比例 = path_level / 15
      congestion  拥堵度 c = (q/15 + l/15 + (1-available)) / 3
      urgency     急迫度 u = w · (r_eff/D) / C   （bit/s ÷ bit/s）
      level       档位 round(7 · min(1, u·c))；重定向时为 None
      action      (function_id, action_id, priority, egress_port)
    """
    # 线上 0..15 的路径等级映射为可用路径比例。
    available = report["path_level"] / 15
    if available < 1 and "backup_port" in demand:
        return dict(available=available, congestion=None, urgency=None, level=None,
                    action=(FUNC_PORT_REDIRECT, 0, 0, demand["backup_port"]))
    congestion = (report["queue_level"] / 15 + report["load_level"] / 15 + (1 - available)) / 3
    deadline_s = max(demand["deadline_ms"], 1) / 1000
    effective_bits = 8 * demand["remaining_bytes"] / (1 - demand["loss_ratio"])
    urgency = demand["weight"] * (effective_bits / deadline_s) / demand["capacity_bps"]
    level = round(7 * min(1, urgency * congestion))
    if level == 0:
        action = (FUNC_NOOP, 0, 0, 0)
    else:
        action = (FUNC_PRIORITY_SET, 0, level, 0)
    return dict(available=available, congestion=congestion, urgency=urgency,
                level=level, action=action)


def decide(report, demand):
    return evaluate(report, demand)["action"]


def queue_only_validity(report, demand, policy=decide):
    """Largest equal-action queue interval at the reported load and path."""
    target = policy(report, demand)
    lo = hi = report["queue_level"]
    while lo and policy(dict(report, queue_level=lo-1), demand) == target:
        lo -= 1
    while hi < 15 and policy(dict(report, queue_level=hi+1), demand) == target:
        hi += 1
    return lo << 12 | hi << 8 | report["load_level"] << 4 | report["path_level"]


def queue_only_covers(code, report):
    return (code != 0 and code >> 12 <= report["queue_level"] <= (code >> 8 & 15)
            and (code & 255) == (report["load_level"] << 4 | report["path_level"]))


def validity(report, demand, policy=decide):
    """01 | lower(5) | upper(5) | path(4). Certify every split, including round ties."""
    target = policy(report, demand)
    def safe(total):
        return all(policy(dict(report,queue_level=q,load_level=total-q),demand)==target
                   for q in range(max(0,total-15),min(total,15)+1))
    lo = hi = report["queue_level"] + report["load_level"]
    if not safe(lo):
        return 0
    while lo and safe(lo-1):
        lo -= 1
    while hi < 30 and safe(hi+1):
        hi += 1
    return 0x4000 | lo << 9 | hi << 4 | report["path_level"]


def covers(code, report):
    total = report["queue_level"] + report["load_level"]
    return (code >> 14 == 1 and (code & 15)==report["path_level"]
            and (code >> 9 & 31) <= total <= (code >> 4 & 31) <= 30)
