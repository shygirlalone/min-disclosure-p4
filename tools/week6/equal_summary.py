"""Validate the two task experiments and join with the archived compiler reports."""

import csv
from pathlib import Path
from statistics import mean, median
import sys

from measure_latency import WARMUP, SAMPLES
from baseline_comparison import WEEK5_ARTIFACTS, WEEK6


def summarize(build):
    target = build["target"]
    task = target.split("_")[1]
    with (WEEK6 / "equal_results" / (target + ".csv")).open() as source:
        rows = [{key: int(value) for key, value in row.items()} for row in csv.DictReader(source)]
    if len(rows) != WARMUP + SAMPLES:
        raise ValueError(f"{target}: incomplete data")
    previous = 0
    for i, row in enumerate(rows):
        active = 20 <= i < 80 or i >= WARMUP
        value = (1 if task == "cms" else 3) if active else 0
        queue = value if task == "queue" else 0
        if (row["serial"], row["requested"], row["qid"]) != (i, value, queue):
            raise ValueError(f"{target}: unexpected action at {i}")
        if not previous < row["tx_ns"] < row["rx_ns"]:
            raise ValueError(f"{target}: timestamp order at {i}")
        previous = row["rx_ns"]
    rows = rows[WARMUP:]
    pps = (SAMPLES - 1) * 1e9 / (rows[-1]["tx_ns"] - rows[0]["tx_ns"])
    nic = [row["rx_ns"] - row["tx_ns"] for row in rows]
    switch = [(row["egress"] - row["ingress"]) % 2**32 for row in rows]
    if any(not 0 < inside < outside for inside, outside in zip(switch, nic)):
        raise ValueError(f"{target}: inconsistent time boundaries")
    return [target, round(pps, 3), max(nic), min(nic), mean(nic), median(nic),
            max(switch), min(switch), mean(switch), median(switch),
            build["srams"], build["tcams"], build["cycles_sum"]]


def main():
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["target", "pps", "nic_max_ns", "nic_min_ns", "nic_mean_ns", "nic_median_ns",
                     "switch_max_ns", "switch_min_ns", "switch_mean_ns", "switch_median_ns",
                     "sram", "tcam", "cycles"])
    with (WEEK5_ARTIFACTS / "equal_v1_compiled/audit.csv").open(encoding="utf-8-sig") as source:
        for build in csv.DictReader(source):
            if build["target"].startswith("eq_"):
                writer.writerow(summarize(build))


if __name__ == "__main__":
    main()
