"""Shared helpers for the deterministic verification suite (verify/)."""
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "verify" / "out"
SCR = OUT / "scratch"
BIN = SCR / "bin"
MEASURED = ROOT / "experiments" / "measured"
S1_ZST = Path(os.environ.get("S1", Path.home() / ".cache" / "cs375" / "S1.lis.zst"))
S1_SHA256 = "33f788b6ea8cdd756e36a420c35ff620223c0d53dadab502e3bed765f2835c74"
REQUESTS, DISTINCT, WINDOW = 3995316, 1309698, 100000
CAPACITIES = (16, 64, 4096, 16384, 65536, 262144, 524288)
BIG = 524288
S1_LIS = SCR / "S1.lis"          # decompressed copy, made by prepare.py
S1_IDS = SCR / "S1.ids.txt"      # one page id per line, for libCacheSim's txt reader
LCS_DIR = Path(os.environ.get("LCS_DIR", Path.home() / ".cache" / "arc-vs-lru" / "libCacheSim"))
LCS_COMMIT = "7f5efb5930ddb339cb72cc51ec31687b5ad172b2"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run(cmd, **kw):
    """Run a command, return stdout text; raise with stderr on failure."""
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))} exited {r.returncode}: {r.stderr.strip()[-400:]}")
    return r.stdout


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, data, fields=None):
    fields = fields or list(data[0])
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(data)


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def measured_summary():
    return {(r["policy"], int(r["capacity"])): r for r in read_csv(MEASURED / "s1-summary.csv")}


def measured_windows(policy, capacity):
    return [r for r in read_csv(MEASURED / "s1-windows.csv")
            if r["policy"] == policy and int(r["capacity"]) == capacity]


def rel(path):
    """Repository-relative or ~-relative display path (keeps outputs machine-neutral)."""
    p = Path(path).resolve()
    for base, label in ((ROOT, ""), (Path.home(), "~/")):
        try:
            return label + str(p.relative_to(base))
        except ValueError:
            pass
    return str(p)


def emit(check, status, evidence):
    print(f"{check} {status}: {evidence}", flush=True)
    return 1 if status == "FAIL" else 0


def need_prepared():
    if not S1_LIS.exists() or not S1_IDS.exists():
        sys.exit("verify/out/scratch/S1.lis missing: run `make verify-prepare` first")
