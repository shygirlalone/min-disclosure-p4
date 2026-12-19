"""Recompute first-packet Case 2 latency and independent prototype MAU totals."""

import csv
import gzip
import json
import statistics
import sys
from pathlib import Path


WEEK5_ARTIFACTS = Path(__file__).resolve().parents[1] / "week5"
BASELINES = ("PLUS", "Sidekick", "Mazu")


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


def main():
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("baseline", "samples", "max_ns", "min_ns", "mean_ns", "median_ns",
                     "stage", "sram", "vliw", "gateway", "hashbit", "alu", "tcam"))
    for name, values in latency_samples().items():
        writer.writerow((name, len(values), max(values), min(values), statistics.mean(values),
                         statistics.median(values), *mau_resources(name)))


if __name__ == "__main__":
    main()
