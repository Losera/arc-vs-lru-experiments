#!/usr/bin/env python3
"""Build page/data.json and page/img/ from the measured data and the verified ledger.

Run from the project folder:  python3 -I "Visual Review/build.py"
Requires Visual Review/verified.json (claims.py) to exist with every claim ok.
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "Visual Review"
PAGE = HERE / "page"
M = ROOT / "Worked" / "measured"

verified = json.loads((HERE / "verified.json").read_text())
bad = [k for k, v in verified.items() if not v["ok"]]
if bad:
    sys.exit(f"unverified claims: {bad}")

summary = list(csv.DictReader(open(M / "s1-summary.csv")))
windows = list(csv.DictReader(open(M / "s1-windows.csv")))
controlled = list(csv.DictReader(open(M / "summary.csv")))

sweep = [{"policy": r["policy"], "capacity": int(r["capacity"]), "rate": float(r["hit_rate"]) * 100,
          "hits": int(r["hits"])} for r in summary]


def win(policy):
    return [r for r in windows if r["policy"] == policy and r["capacity"] == "524288"]


wi, wf = win("Integer"), win("Fractional")
window_rows = [{"n": k + 1, "start": int(i["start"]), "gain": int(f["hits"]) - int(i["hits"]),
                "p_int": float(i["p_end"]), "p_frac": float(f["p_end"])} for k, (i, f) in enumerate(zip(wi, wf))]

shift = {r["policy"]: [int(r[f"pass{k}"]) for k in range(1, 5)]
         for r in controlled if r["scenario"] == "shift" and r["capacity"] == "16"}

trace = [int(line.split()[0]) for line in (ROOT / "Worked" / "precision.lis").read_text().split("\n") if line.strip()]

data = {"v": {k: v["value"] for k, v in verified.items()},
        "labels": {k: v["label"] for k, v in verified.items()},
        "sweep": sweep, "windows": window_rows, "shift": shift, "trace": trace, "trace_capacity": 6}
(PAGE / "data.json").write_text(json.dumps(data, separators=(",", ":")))

img = PAGE / "img"
img.mkdir(exist_ok=True)
for name, pdf in (("report", "CS375 - Adaptive Caching - Report.pdf"),):
    subprocess.run(["pdftoppm", "-r", "45", "-png", str(ROOT / pdf), str(img / name)], check=True)
print("data.json:", len(sweep), "sweep rows,", len(window_rows), "windows; images:",
      sorted(p.name for p in img.iterdir()))
