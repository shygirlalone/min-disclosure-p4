#!/usr/bin/env python3
"""md_policy_selftest.py —— 规则模型（md/08）的自检脚本

用途：Week4 第 (3) 项「检验生成动作的模型本身，输入输出是否正常」的证据。
不依赖交换机、不依赖 agent，纯函数级验证。

    python3 tools/md_policy_selftest.py            # 表格 + PASS/FAIL
    python3 tools/md_policy_selftest.py --json     # 机器可读

覆盖：空闲/拥塞/路径全断/部分降级/权重 0/需求变化/拥塞单调/档位上限/重传放大。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from proto.constants import FUNC_NOOP, FUNC_PORT_REDIRECT, FUNC_PRIORITY_SET
from tools import md_policy

BASE = dict(remaining_bytes=160000, deadline_ms=1, weight=1,
            loss_ratio=0, capacity_bps=1_000_000_000)


def d(**kw):
    cfg = dict(BASE)
    cfg.update(kw)
    return cfg


def rep(q=0, l=0, p=15):
    return dict(queue_level=q, load_level=l, path_level=p)


NOOP = (FUNC_NOOP, 0, 0, 0)


def pri(n):
    return (FUNC_PRIORITY_SET, 0, n, 0)


# (名称, report, demand, 期望动作, 期望 level)
CASES = [
    ("空闲 + 满分路径", rep(0, 0, 15), d(), NOOP, 0),
    ("拥塞满 + 满分路径", rep(15, 15, 15), d(), pri(6), 6),
    ("路径全断（无备用口）", rep(0, 0, 0), d(), pri(3), 3),
    ("路径全断 + 备用口", rep(0, 0, 0), d(backup_port=172),
     (FUNC_PORT_REDIRECT, 0, 0, 172), None),
    ("路径 14/15 + 备用口", rep(0, 0, 14), d(backup_port=172),
     (FUNC_PORT_REDIRECT, 0, 0, 172), None),
    ("权重 0（可完全让路）", rep(15, 15, 0), d(weight=0), NOOP, 0),
    ("需求减半（同拥塞）", rep(15, 15, 15), d(remaining_bytes=80000), pri(3), 3),
    ("档位上限（极急 + 极堵）", rep(15, 15, 0, ),
     d(remaining_bytes=1_000_000), pri(7), 7),
    ("时限极长（不着急）", rep(15, 15, 0), d(deadline_ms=1_000_000), NOOP, 0),
    ("重传 50%（工作量翻倍）", rep(0, 0, 0), d(loss_ratio=0.5), pri(6), 6),
]

# 单调性：固定 demand 与路径，q/l 递增时 level 不应下降
MONO = [(q, l) for q, l in ((0, 0), (5, 5), (10, 10), (15, 15))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    rows, failed = [], 0
    for name, report, demand, want_action, want_level in CASES:
        out = md_policy.evaluate(report, demand)
        ok = (out["action"] == want_action) and (out["level"] == want_level)
        failed += 0 if ok else 1
        rows.append(dict(
            name=name,
            q=report["queue_level"], l=report["load_level"], p=report["path_level"],
            w=demand["weight"], remaining=demand["remaining_bytes"],
            urgency=None if out["urgency"] is None else round(out["urgency"], 3),
            congestion=None if out["congestion"] is None else round(out["congestion"], 3),
            level=out["level"],
            action=list(out["action"]),
            ok=ok,
        ))

    mono_levels = [md_policy.evaluate(rep(q, l, 15), d())["level"] for q, l in MONO]
    mono_ok = all(b >= a for a, b in zip(mono_levels, mono_levels[1:]))
    failed += 0 if mono_ok else 1

    if args.json:
        print(json.dumps(dict(cases=rows, monotonic=dict(
            points=MONO, levels=mono_levels, ok=mono_ok),
            failed=failed), ensure_ascii=False, indent=2))
        return 0 if failed == 0 else 1

    print(f"{'用例':<22}{'q':>3}{'l':>3}{'p':>4}{'w':>5}{'r(B)':>8}"
          f"{'u':>7}{'c':>7}{'level':>6}  {'action':<20}结果")
    print("-" * 96)
    for r in rows:
        u = "-" if r["urgency"] is None else f"{r['urgency']:.3f}"
        c = "-" if r["congestion"] is None else f"{r['congestion']:.3f}"
        lv = "-" if r["level"] is None else r["level"]
        act = f"func={r['action'][0]} pri={r['action'][2]} port={r['action'][3]}"
        print(f"{r['name']:<22}{r['q']:>3}{r['l']:>3}{r['p']:>4}{r['w']:>5}"
              f"{r['remaining']:>8}{u:>7}{c:>7}{lv:>6}  {act:<20}"
              f"{'PASS' if r['ok'] else 'FAIL'}")

    print("-" * 96)
    print("单调性 (q,l) =", MONO, "→ level =", mono_levels,
          "PASS" if mono_ok else "FAIL")
    print(f"\n合计：{len(rows) + 1} 项，失败 {failed} 项")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
