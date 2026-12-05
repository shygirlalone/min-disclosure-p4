#!/usr/bin/env python3
"""perm_ctl.py —— 贡献3：交换机控制面（发许可证 + 装授权表）

跑在交换机上（需要 bfrt_grpc；先 `source /root/bf-sde-9.10.0/set_sde.bash`）：

    # 1) 只发许可证（不装表，便于先看服务器是否收到）
    python3 perm_ctl.py --policy perm.json --server 192.168.123.50:9999 --no-install

    # 2) 正式：装 auth_check 表 + 发许可证
    python3 perm_ctl.py --policy perm.json --server 192.168.123.50:9999

    # 3) 撤销
    python3 perm_ctl.py --policy perm.json --server 192.168.123.50:9999 --revoke

perm.json 格式（数组，每项一台服务器）：
[
  {"mac": "0c:42:a1:7a:c6:09", "functions": [6], "validity_s": 300, "quota": 0}
]

说明：
- 交换机侧按 (源 MAC, function_id) 查 auth_check 表；没配 = 拒绝。
- REVOKE 的 function_id 为 0，所以每条策略都会额外写 (mac, 0)，否则
  合法服务器也发不出 REVOKE。
- 许可证走 UDP（默认 9999），不经数据面，不占 P4 stage。
"""
import argparse
import glob
import json
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from perm_proto import (MSG_GRANT, MSG_REVOKE, TICKS_PER_S, mac_to_int,
                        mask_from_functions, pack_permit)


def _bootstrap_bfrt() -> bool:
    cands = []
    if os.environ.get("SDE_INSTALL"):
        cands.append(os.environ["SDE_INSTALL"])
    cands += sorted(glob.glob("/root/bf-sde-*/install"), reverse=True)
    for inst in cands:
        base = os.path.join(inst, "lib", "python3.7", "site-packages")
        for p in (os.path.join(base, "tofino", "bfrt_grpc"),
                  os.path.join(base, "tofino"), base):
            if os.path.isdir(p) and p not in sys.path:
                sys.path.insert(0, p)
        try:
            import bfrt_grpc.client  # noqa: F401
            return True
        except ImportError:
            continue
    return False


def load_policy(path: str):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        data = [data]
    for d in data:
        if "mac" not in d or "functions" not in d:
            raise ValueError(f"policy entry missing mac/functions: {d}")
    return data


def install_entries(policy, bfrt_server: str, prog: str) -> int:
    try:
        from bfrt_grpc import client as gc
    except ImportError:
        if not _bootstrap_bfrt():
            print("!! 找不到 bfrt_grpc：先 source /root/bf-sde-9.10.0/set_sde.bash，"
                  "或用 --no-install 只发许可证", file=sys.stderr)
            return -1
        from bfrt_grpc import client as gc

    client = gc.ClientInterface(grpc_addr=bfrt_server, client_id=0, device_id=0)
    info = client.bfrt_info_get(prog)
    target = gc.Target(device_id=0, pipe_id=0xFFFF)
    tbl = info.table_get("pipe.MyIngress.auth_check")

    n = 0
    for ent in policy:
        mac = ent["mac"]
        funcs = list(ent["functions"]) + [0]          # 0 = REVOKE 用
        for fn in funcs:
            key = tbl.make_key([
                gc.KeyTuple("hdr.ethernet.srcAddr", mac_to_int(mac)),
                gc.KeyTuple("hdr.action_label.function_id", int(fn)),
            ])
            data = tbl.make_data([], action_name="MyIngress.auth_pass")
            try:
                tbl.entry_add(target, key_list=[key], data_list=[data], p4_name=prog)
                n += 1
            except Exception as ex:                    # 已存在 -> 改成 mod
                try:
                    tbl.entry_mod(target, key_list=[key], data_list=[data], p4_name=prog)
                    n += 1
                except Exception as ex2:
                    print(f"!! 装表失败 {mac}/{fn}: {ex} / {ex2}", file=sys.stderr)
    return n


def uninstall_entries(policy, bfrt_server: str, prog: str) -> int:
    try:
        from bfrt_grpc import client as gc
    except ImportError:
        if not _bootstrap_bfrt():
            print("!! 找不到 bfrt_grpc，无法撤表", file=sys.stderr)
            return -1
        from bfrt_grpc import client as gc
    client = gc.ClientInterface(grpc_addr=bfrt_server, client_id=0, device_id=0)
    info = client.bfrt_info_get(prog)
    target = gc.Target(device_id=0, pipe_id=0xFFFF)
    tbl = info.table_get("pipe.MyIngress.auth_check")
    n = 0
    for ent in policy:
        for fn in list(ent["functions"]) + [0]:
            key = tbl.make_key([
                gc.KeyTuple("hdr.ethernet.srcAddr", mac_to_int(ent["mac"])),
                gc.KeyTuple("hdr.action_label.function_id", int(fn)),
            ])
            try:
                tbl.entry_del(target, key_list=[key], p4_name=prog)
                n += 1
            except Exception:
                pass
    return n


def send_permits(policy, addr: str, port: int, revoke: bool, seq: int) -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    n = 0
    for ent in policy:
        mask = mask_from_functions(ent["functions"])
        quote = int(ent.get("validity_s", 300))
        ticks = int(min(0xFFFE, max(1, quote * TICKS_PER_S)))
        pkt = pack_permit(
            subject_mac=ent["mac"], func_mask=mask,
            quota=int(ent.get("quota", 0)),
            expiry_ticks=ticks, sequence=seq,
            msg_type=MSG_REVOKE if revoke else MSG_GRANT,
        )
        sock.sendto(pkt, (addr, port))
        n += 1
        print(f"  -> {'REVOKE' if revoke else 'GRANT'} {ent['mac']} "
              f"funcs={sorted(ent['functions'])} validity={quote}s quota={ent.get('quota', 0)}")
    sock.close()
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", required=True, help="perm.json 路径")
    ap.add_argument("--server", default="127.0.0.1:9999",
                    help="服务器 UDP 目标（ip:port）")
    ap.add_argument("--bfrt-server", default="localhost:50052")
    ap.add_argument("--prog", default="min_disc")
    ap.add_argument("--no-install", action="store_true", help="只发许可证，不写 auth_check 表")
    ap.add_argument("--no-send", action="store_true", help="只写表，不发许可证")
    ap.add_argument("--revoke", action="store_true", help="撤表 + 发 REVOKE")
    args = ap.parse_args()

    policy = load_policy(args.policy)
    addr, port = args.server.rsplit(":", 1)
    port = int(port)

    if args.revoke:
        if not args.no_install:
            n = uninstall_entries(policy, args.bfrt_server, args.prog)
            print(f"auth_check 删除 {n} 条")
        if not args.no_send:
            send_permits(policy, addr, port, revoke=True, seq=int(time.time()) & 0xFFFFFFFF)
        return 0

    if not args.no_install:
        n = install_entries(policy, args.bfrt_server, args.prog)
        if n < 0:
            return 2
        print(f"auth_check 写入 {n} 条（含每条策略的 func=0/REVOKE）")

    if not args.no_send:
        n = send_permits(policy, addr, port, revoke=False, seq=int(time.time()) & 0xFFFFFFFF)
        print(f"已发送 {n} 份许可证 -> {addr}:{port}")

    print("[OK] perm_ctl 完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
