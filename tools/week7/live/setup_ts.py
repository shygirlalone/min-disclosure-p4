"""Set up the isolated min_disc benchmark or read its hardware state via BFRT."""

import argparse
import json
import time

from tools.md_ctl import gc, install_contract, install_flows
from proto.constants import FUNC_PORT_REDIRECT, FUNC_PRIORITY_SET


import os
PROGRAM = os.environ["PROGRAM"]
DEV_PORT = 164
FLOW = dict(src="192.0.2.1", dst="192.0.2.2", sport=40001, dport=443)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", action="store_true")
    parser.add_argument("--server-mac", default="0c:42:a1:7a:b3:91")
    args = parser.parse_args()
    client = gc.ClientInterface(grpc_addr="localhost:50052", client_id=19, device_id=0)
    try:
        info = client.bfrt_info_get(PROGRAM)
        target = gc.Target(device_id=0, pipe_id=0xffff)

        def read(table, keys, from_hw=True):
            key = table.make_key([gc.KeyTuple(name, value) for name, value in keys])
            return next(table.entry_get(target, [key], {"from_hw": from_hw}, p4_name=PROGRAM))[0].to_dict()

        handle = info.table_get("$PORT_HDL_INFO")
        mapped = read(handle, [("$CONN_ID", 5), ("$CHNL_ID", 0)], from_hw=False)
        if mapped["$DEV_PORT"] != DEV_PORT:
            raise RuntimeError("unexpected port mapping for 5/0")
        port = info.table_get("$PORT")
        port_keys = [("$DEV_PORT", DEV_PORT)]
        if args.setup:
            key = port.make_key([gc.KeyTuple(*port_keys[0])])
            config = port.make_data([
                gc.DataTuple("$SPEED", str_val="BF_SPEED_10G"),
                gc.DataTuple("$FEC", str_val="BF_FEC_TYP_NONE"),
                gc.DataTuple("$PORT_ENABLE", bool_val=True),
            ])
            existing = port.entry_get(target, None, {"from_hw": False}, p4_name=PROGRAM)
            if not any(k.to_dict()["$DEV_PORT"]["value"] == DEV_PORT for _, k in existing):
                port.entry_add(target, [key], [config], p4_name=PROGRAM)
            if PROGRAM != "min_disc_week7":
                for _ in range(15):
                    if read(port,port_keys)["$PORT_UP"]: return
                    time.sleep(1)
                raise RuntimeError("no link")
            install_flows(info,target,PROGRAM,[dict(FLOW,sport=40000+i) for i in range(1,12)])
            from tools.md_ctl import add,ip_to_int
            add(None, info, target, PROGRAM, 'pipe.MyEgress.report_dst',
                [gc.KeyTuple('hdr.ipv4.dstAddr',ip_to_int(FLOW['dst']))],
                'MyEgress.set_report_ok',[gc.DataTuple('ok',1)])
            grant = {"server_mac": args.server_mac, "flows": {"1": [
                [FUNC_PRIORITY_SET, 0, 1, 0], [FUNC_PRIORITY_SET, 0, 3, 0],
                
            ]}}
            grant["flows"]={str(i):grant["flows"]["1"] for i in range(1,12)}
            install_contract(info.table_get("pipe.MyIngress.ing_label_type"), target, PROGRAM, grant)
        for _ in range(15 if args.setup else 1):
            status = read(port, port_keys)
            if status["$PORT_UP"]:
                break
            time.sleep(1)
        if not status["$PORT_UP"]:
            raise RuntimeError("port 5/0 is down")

        tables = {table.info.name_get() for table in info.table_dict.values()}
        cache = {}
        for bank, names in (("MyIngress", ("reg_ing_lbl", "reg_ing_action", "reg_ing_pri", "reg_ing_port")),
                            ("MyEgress", ("reg_label", "reg_pkt_seq"))):
            for name in names:
                path = f"pipe.{bank}.{name}"
                if path in tables:
                    values = read(info.table_get(path), [("$REGISTER_INDEX", 1)])
                    value = values[f"{bank}.{name}.f1"]
                    cache[name] = value[DEV_PORT >> 7] if isinstance(value, list) else value
        queues = {}
        if "pipe.MyEgress.week4_egress_queue" in tables:
            queue = info.table_get("pipe.MyEgress.week4_egress_queue")
            for qid in range(8):
                values = read(queue, [("$COUNTER_INDEX", qid)])
                queues[qid] = values["$COUNTER_SPEC_PKTS"]
        print(json.dumps(dict(cache=cache, queues=queues)))
    finally:
        client.tear_down_stream()


if __name__ == "__main__":
    main()

