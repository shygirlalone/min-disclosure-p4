#!/usr/bin/env python3
"""make_observe_p4.py —— 生成 Week4 观测版 P4（不改原文件）

Week4 第 (4) 项要读「实际出队编号」的包数：`min_disc.p4` 里已有一段
`#ifdef MD_WEEK4_QUEUE_OBSERVE` 的代码（egress 计数器 week4_egress_queue）。
本脚本只在源文件第一行加该宏，生成一个新文件，原文件保持不动。

    python3 tools/make_observe_p4.py
    # 产物：p4/min_disc_observe.p4

上机编译（交换机）：

    # 1) 备份正常版
    cp /root/bf-sde-9.10.0/p4learn/min_disc/min_disc.p4 /tmp/min_disc.normal.p4
    # 2) 换成观测版
    cp /root/bf-sde-9.10.0/p4learn/min_disc/p4/min_disc_observe.p4 \
       /root/bf-sde-9.10.0/p4learn/min_disc/min_disc.p4
    # 3) 正常编译/安装/重启（程序名仍是 min_disc）
    cd /root/bf-sde-9.10.0/build_md && make -j4 min_disc && make install
    # 4) 测完恢复
    cp /tmp/min_disc.normal.p4 /root/bf-sde-9.10.0/p4learn/min_disc/min_disc.p4

读数：`python3 tools/md_ctl.py --server-ip <IP> --dump-queue`
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MACRO = "#define MD_WEEK4_QUEUE_OBSERVE"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "p4", "min_disc.p4"))
    ap.add_argument("--out", default=os.path.join(ROOT, "p4", "min_disc_observe.p4"))
    args = ap.parse_args()

    with open(args.src, encoding="utf-8") as f:
        body = f.read()
    if MACRO in body:
        print(f"{args.src} 已含宏，直接复制")
        out_text = body
    else:
        out_text = MACRO + "\n" + body

    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(out_text)
    print(f"已生成 {args.out}（{len(out_text)} 字节）")
    print("上机：备份原 min_disc.p4 → 用它覆盖 → make min_disc / make install → 重启")
    return 0


if __name__ == "__main__":
    sys.exit(main())
