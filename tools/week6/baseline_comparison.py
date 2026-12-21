"""Recompute prototype latency, optionally using the Week5 Case 2 reference."""

import argparse
import csv
import gzip
import json
import statistics
import sys
from pathlib import Path

from measure_latency import SAMPLES, WARMUP

WEEK6 = Path(__file__).resolve().parent
WEEK5_ARTIFACTS = WEEK6.parent / "week5"
BASELINES = ("PLUS", "Sidekick", "Mazu")
MIN_DISC = ("min_disc_before", "min_disc_after", "min_disc_slots", "min_disc_short", "min_disc_bits")


def latency_samples():
    samples = {name: [] for name in BASELINES}
    trials = set()
    with gzip.open(WEEK5_ARTIFACTS / "case2_results/hardware.gz", "rt", encoding="utf-8") as trace:
        next(trace)  # Calibration record.
        for line in trace:
            trial = json.loads(line)
            method = trial["method"]
            if method not in samples:
                continue
            key = (method, trial["shape"], trial["seed"])
            packet = trial["raw"][0]
            if key in trials or packet["serial"] != 0 or packet["method"] != method:
                raise ValueError(f"Unexpected trial or packet order: {key}")
            if (packet["depth"], packet["queue"], packet["requested"]) != (0, 0, 0):
                raise ValueError(f"First packet did not enter an empty Q0: {key}")
            latency = (packet["egress"] - packet["ingress"]) % (2**32)
            if not 0 < latency < 100_000:
                raise ValueError(f"Unexpected first-packet latency: {key}, {latency} ns")
            trials.add(key)
            samples[method].append(latency)
    if any(len(values) != 40 for values in samples.values()):
        raise ValueError("Expected 40 distinct Case 2 trials per baseline")
    return samples


def mau_resources(method):
    if method in MIN_DISC:
        report = WEEK6 / "latency_results" / f"{method}_mau.txt"
    else:
        report = WEEK5_ARTIFACTS / f"{method.lower()}_results/mau.resources.log"
    header = []
    active_stages = []
    for line in report.read_text(encoding="utf-8").splitlines():
        fields = [field.strip() for field in line.split("|")[1:-1]]
        if not fields:
            continue
        if fields[0] == "Stage Number":
            header = fields[1:]
        elif header and fields[0].isdigit() and any(map(int, fields[1:])):
            active_stages.append(int(fields[0]))
        elif fields[0] == "Totals":
            totals = dict(zip(header, map(int, fields[1:])))
            return (len(active_stages), totals["SRAM"], totals["VLIW Instr"], totals["Gateway"],
                    totals["Hash Bit"], totals["Meter ALU"] + totals["Stats ALU"], totals["TCAM"])
    raise ValueError(f"Missing MAU totals in {report}")


def prototype_samples(method):
    with (WEEK6 / "latency_results" / f"{method.lower()}.csv").open(newline="", encoding="ascii") as trace:
        records = list(csv.DictReader(trace))
    if len(records) != SAMPLES:
        raise ValueError(f"Expected {SAMPLES} samples for {method}")
    times = []
    samples = []
    for seq, row in enumerate(records, WARMUP + 1):
        tx, rx, latency = (int(row[key]) for key in ("tx_hw_ns", "rx_hw_ns", "latency_ns"))
        if (int(row["seq"]) != seq or not 0 < latency == rx - tx
                or (times and tx <= times[-1])):
            raise ValueError(f"Invalid sample for {method}, sequence {seq}")
        times.append(tx)
        samples.append(latency)
    return samples, (len(times) - 1) * 1e9 / (times[-1] - times[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--case2", action="store_true", help="use the shared pipeline reference")
    mode.add_argument("--min-disc", action="store_true", help="compare min_disc builds")
    mode.add_argument("--all", action="store_true", help="compare all independent builds")
    args = parser.parse_args()
    reference = latency_samples() if args.case2 else None
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("baseline", "samples", "max_ns", "min_ns", "mean_ns", "median_ns",
                     "stage", "sram", "vliw", "gateway", "hashbit", "alu", "tcam", "tx_pps"))
    methods = MIN_DISC if args.min_disc else BASELINES
    if args.all:
        methods = BASELINES + MIN_DISC
    for name in methods:
        values, rate = (reference[name], "") if args.case2 else prototype_samples(name)
        writer.writerow((name, len(values), max(values), min(values), statistics.mean(values),
                         statistics.median(values), *mau_resources(name), rate))


if __name__ == "__main__":
    main()
