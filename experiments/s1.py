"""Pin, validate and replay the single-page S1 trace. No network use except fetch."""
import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
from array import array
from collections import OrderedDict
from pathlib import Path

from analyze import require

REVISION = "ef0a9de8cf0202a1f2fee186a0af497774b0f0a9"
URL = f"https://raw.githubusercontent.com/moka-rs/cache-trace/{REVISION}/arc/S1.lis.zst"
SHA256 = "33f788b6ea8cdd756e36a420c35ff620223c0d53dadab502e3bed765f2835c74"
COUNT, UNIQUE, WINDOW = 3995316, 1309698, 100000
CAPACITIES = (16, 64, 4096, 16384, 65536, 262144, 524288)
PILOT = {"LRU": 947330, "Integer": 1326566, "Fractional": 1335588}
ROOT = Path(__file__).resolve().parent


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    require(digest.hexdigest() == SHA256, f"wrong S1 checksum for {path}")


def fetch(path):
    if path.exists():
        checksum(path)
        print("Using existing verified S1 file", path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        tmp = Path(temp) / "download"
        subprocess.run(["curl", "-L", "--fail", "--silent", "--show-error", "--retry", "2",
                        "--max-time", "120", "--output", tmp, URL], check=True)
        checksum(tmp)
        tmp.replace(path)
    print("Downloaded and verified", path)


def decode(source, dest):
    checksum(source)
    with dest.open("wb") as output:
        subprocess.run(["zstd", "-dc", "--", source], stdout=output, check=True)
    # Independent parse for the LRU oracle, including the single-page constraint.
    ids = array("i")
    with dest.open("rb") as data:
        for i, line in enumerate(data, 1):
            fields = line.split()
            if len(fields) != 4 or not fields[0].isdigit() or fields[1:] != [b"1", b"0", b"0"]:
                raise ValueError(f"bad S1 record {i}")
            ids.append(int(fields[0]))
    require(len(ids) == COUNT and len(set(ids)) == UNIQUE, "S1 request count or footprint")
    print(f"S1 verified: {COUNT:,} requests, {UNIQUE:,} distinct IDs", flush=True)
    return ids


def lru_hits(ids, capacity, width):
    """Oldest at the front, no shared code with the C++ list/index."""
    pages = OrderedDict()
    totals = []
    for start in range(0, len(ids), width):
        hits = 0
        for page in ids[start:start+width]:
            if page in pages:
                hits += 1
                pages.move_to_end(page)
            else:
                pages[page] = None
                if len(pages) > capacity:
                    pages.popitem(last=False)
        totals.append(hits)
    return totals


def fixed_hits(ids, capacity, width):
    """Independent p=0 control. Prefer a T1 victim whenever there is one."""
    t1, t2, b1, b2 = (OrderedDict() for _ in range(4))
    windows = []
    for start in range(0, len(ids), width):
        hits = 0
        for page in ids[start:start+width]:
            if page in t1 or page in t2:
                hits += 1
                t1.pop(page, None)
                t2[page] = None
                t2.move_to_end(page)
                continue
            ghost = page in b1 or page in b2
            if len(t1) == capacity:
                t1.popitem(last=False)
            elif len(t1) + len(t2) == capacity:
                if not ghost:
                    if len(t1) + len(b1) == capacity:
                        b1.popitem(last=False)
                    elif len(b1) + len(b2) == capacity:
                        b2.popitem(last=False)
                source, history = (t1, b1) if t1 else (t2, b2)
                victim, _ = source.popitem(last=False)
                history[victim] = None
            if ghost:
                b1.pop(page, None)
                b2.pop(page, None)
                t2[page] = None
            else:
                t1[page] = None
        windows.append(hits)
    return windows


def summarize(rows, ids, cap, width, policies):
    expected = lru_hits(ids, cap, width)
    require(len(rows) == len(expected) * len(policies), (cap, "window count"))
    summary = []
    for name in policies:
        group = [r for r in rows if r["policy"] == name]
        require(len(group) == len(expected), (cap, name, "incomplete policy"))
        if name == "Fixed0":
            require([int(r["hits"]) for r in group] == fixed_hits(ids, cap, width),
                    (cap, "fixed-zero oracle"))
        totals = dict.fromkeys(["hits", "misses", "p_changes", "b1_matches", "b2_matches"], 0)
        for i, row in enumerate(group):
            context = (cap, name, i)
            size = min(width, len(ids) - i * width)
            require(int(row["capacity"]) == cap and int(row["start"]) == i * width
                    and int(row["requests"]) == size, (context, "offsets"))
            hits, misses = int(row["hits"]), int(row["misses"])
            require(hits + misses == size and min(hits, misses) >= 0, (context, "counts"))
            require(0 <= int(row["resident_end"]) <= cap and 0 <= int(row["ghosts_end"]) <= cap,
                    (context, "metadata"))
            if name == "LRU":
                require(hits == expected[i] and int(row["ghosts_end"]) == 0, (context, "LRU oracle"))
            else:
                target = float(row["p_end"])
                changes = int(row["p_changes"])
                b1, b2 = int(row["b1_matches"]), int(row["b2_matches"])
                require(0 <= target <= cap and min(b1, b2) >= 0 and 0 <= changes <= b1+b2 <= misses,
                        (context, "target or histories"))
                if name == "Fixed0":
                    require(target == changes == 0, (context, "frozen target"))
                if name == "Integer":
                    require(target.is_integer(), (context, "integer target"))
            for key in totals:
                if row[key] != "NA":
                    totals[key] += int(row[key])
        require(totals["hits"] + totals["misses"] == len(ids), (cap, name, "overall counts"))
        if name == "LRU":
            totals.update(p_changes="NA", b1_matches="NA", b2_matches="NA")
        summary.append(dict(policy=name, capacity=cap, requests=len(ids), **totals,
                            hit_rate=f'{totals["hits"]/len(ids):.10f}',
                            resident_end=group[-1]["resident_end"], ghosts_end=group[-1]["ghosts_end"]))
    return summary


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def replay(folder, temp, ids):
    outputs, totals = [], []
    for cap in CAPACITIES:
        args = [ROOT / "trace_replay", "--input", temp / "S1.lis", "--capacity", str(cap),
                "--window", str(WINDOW)]
        names = ["LRU", "Integer", "Fractional"]
        if cap == CAPACITIES[-1]:
            args.append("--fixed-zero")
            names.append("Fixed0")
        completed = subprocess.run(args, text=True, stdout=subprocess.PIPE, check=True)
        rows = list(csv.DictReader(io.StringIO(completed.stdout)))
        summary = summarize(rows, ids, cap, WINDOW, names)
        if cap == CAPACITIES[-1]:
            for r in summary:
                if r["policy"] in PILOT:
                    require(r["hits"] == PILOT[r["policy"]], (r, "pilot disagreement"))
        outputs.extend(rows)
        totals.extend(summary)
        print(cap, " ".join(f'{r["policy"]} {r["hits"]:,}' for r in summary), flush=True)
    # Publish only validated runs. The accepted measurements are kept separately.
    folder.mkdir(parents=True, exist_ok=True)
    write_csv(folder / "s1-windows.csv", outputs)
    write_csv(folder / "s1-summary.csv", totals)
    manifest = dict(url=URL, sha256=SHA256, requests=COUNT, distinct=UNIQUE, window=WINDOW,
                    capacities=CAPACITIES, fixed_zero_capacity=CAPACITIES[-1], cold_start=True,
                    compiler=os.environ.get("BUILD_CXX"), flags=os.environ.get("BUILD_FLAGS"),
                    precision="binary64, integer ratio in Integer mode, exact B2 tie comparison")
    (folder / "s1-run.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fetch", "verify", "replay"))
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=Path("rerun"))
    args = parser.parse_args()
    if args.action == "fetch":
        fetch(args.source)
        return
    if not args.source.is_file():
        raise ValueError(f"No S1 file at {args.source}. Run make fetch-s1 or set S1=PATH.")
    with tempfile.TemporaryDirectory() as work:
        temp = Path(work)
        ids = decode(args.source, temp / "S1.lis")
        if args.action == "replay":
            require(args.out.resolve() != ROOT / "measured", "choose a separate replay directory")
            replay(args.out, temp, ids)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
