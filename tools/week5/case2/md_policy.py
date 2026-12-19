"""Week4 implementation of the decision model in md/08."""

import json
import math
from pathlib import Path

from proto.constants import FUNC_NOOP, FUNC_PORT_REDIRECT, FUNC_PRIORITY_SET


def load(path):
    demands = json.loads(Path(path).read_text(encoding="utf-8"))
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
        if (cfg["remaining_bytes"] <= 0 or cfg["deadline_ms"] <= 0 or cfg["capacity_bps"] <= 0
                or not 0 <= cfg["weight"] <= 1 or not 0 <= cfg["loss_ratio"] < 1):
            raise ValueError("demand values out of range")
        if "backup_port" in cfg and (type(cfg["backup_port"]) is not int
                                      or not 0 <= cfg["backup_port"] <= 255):
            raise ValueError("backup_port must be in 0..255")
    return demands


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
