"""Summarize JMeter CSV results without mixing warmup samples."""

import csv
import statistics
import sys
from pathlib import Path


def summarize(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 100:
        raise ValueError(f"{path}: expected 100 measured requests, got {len(rows)}")
    elapsed = sorted(int(row["elapsed"]) for row in rows)
    errors = sum(row["success"].lower() != "true" for row in rows)
    p95 = elapsed[94]  # nearest-rank P95 for n=100
    return len(rows), statistics.median(elapsed), p95, errors / len(rows)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: python services/summarize_load.py results/wps_1.csv results/wps_5.csv results/wps_10.csv")
    print("file,samples,median_ms,p95_ms,error_rate")
    for filename in sys.argv[1:]:
        count, median, p95, error = summarize(Path(filename))
        print(f"{filename},{count},{median},{p95},{error:.2%}")
