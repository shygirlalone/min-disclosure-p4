"""Read-only BFRT snapshot. Run on switch after traffic stops."""
import json
import os
import sys


def snapshot(read):
    result = {"queues": {}, "cats": []}
    for q in range(32):
        count = sum(read("MyEgress.queue_packets", q, True))
        if count:
            result["queues"][q] = count
    for cat in range(1, 11):
        count = sum(read("MyIngress.observations", cat, True))
        if not count:
            continue
        fields = ["psn", "pse", "sent", "echo"]
        values = [read("MyIngress.last_"+k, cat, False) for k in fields]
        if len(set(map(len, values))) != 1:
            raise ValueError("inconsistent per-pipe register lengths")
        pipes = {}
        for pipe, row in enumerate(zip(*values)):
            psn, pse, sent, echo = row
            if psn or pse:
                pipes[pipe] = dict(zip(fields, row))
                if psn and psn == pse:
                    pipes[pipe]["pair_gap_ticks"] = (echo-sent) & 0xffffffff
        result["cats"].append(dict(cat=cat, packets=count, pipes=pipes))
    return result


def main():
    base = os.path.join(os.environ["SDE_INSTALL"], "lib/python3.7/site-packages")
    sys.path[:0] = [base, base+"/tofino", base+"/tofino/bfrt_grpc"]
    import bfrt_grpc.client as gc
    name = "week5_plus"
    client = gc.ClientInterface(grpc_addr="localhost:50052", client_id=7, device_id=0)
    try:
        info = client.bfrt_info_get(name)
        target = gc.Target(device_id=0, pipe_id=0xffff)

        def read(table, index, counter):
            tbl = info.table_get("pipe."+table)
            key = "$COUNTER_INDEX" if counter else "$REGISTER_INDEX"
            req = tbl.make_key([gc.KeyTuple(key, index)])
            data, _ = next(tbl.entry_get(target, [req], {"from_hw": True}, p4_name=name))
            for field, value in data.to_dict().items():
                if (counter and "PKTS" in field.upper()) or (not counter and "MyIngress" in field):
                    return value if isinstance(value, (tuple, list)) else [value]
            raise KeyError(table)
        print(json.dumps(snapshot(read), indent=2))
    finally:
        client.tear_down_stream()


if __name__ == "__main__":
    main()
