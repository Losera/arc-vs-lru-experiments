"""Check paired traces and regenerate the measurements used in the report."""
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

POLICIES = ("LRU", "ARC", "Fixed0")
HOT = list(range(12))


def require(ok, context):
    if not ok:
        raise ValueError(f"check failed: {context}")


def check_baseline(folder):
    def read(path):
        with path.open(newline="") as stream:
            data = list(csv.DictReader(stream))
        keyed = {(r["workload"], r["capacity"], r["seed"], r["policy"]): r for r in data}
        require(len(data) == len(keyed) == 48, path)
        return keyed

    original = read(Path(__file__).with_name("results.csv"))
    new = read(folder / "baseline.csv")
    for key, old in original.items():
        row = new[key]
        for k in old.keys() - {"ns_per_access"}:
            require(row[k] == old[k], (key, k))
        counts = list(map(int, row["windows"].split(";")))
        require(len(counts) == 12 and sum(counts) == int(row["hits"]), (key, "hits"))
        expected = str(1000 - counts[8]) if key[0] == "scan" else "NA"
        require(row["return_misses"] == expected, (key, "scan return"))
        samples = list(map(float, row["samples_ns"].split(";")))
        require(len(samples) == 9 and min(samples) > 0 and median(samples) == float(row["median_ns"]),
                (key, "timing"))
    return list(new.values())


def check_study(stream):
    runs = defaultdict(list)
    for raw in csv.DictReader(stream):
        row = {k: v if k in ("scenario", "policy", "phase", "ids") or v == "NA" else int(v)
               for k, v in raw.items()}
        key = tuple(row[k] for k in ("scenario", "capacity", "scan_length", "seed", "policy"))
        runs[key].append(row)

    paired = {}
    permutations = {}
    expected = set()
    for cap in (16, 64):
        for policy in POLICIES:
            expected.add(("shift", cap, 0, 0, policy))
            for length in (0, cap - 13, cap - 12, cap - 11, cap, cap * 2):
                expected.add(("ordered", cap, length, 0, policy))
                for seed in range(1, 11):
                    expected.add(("shuffled", cap, length, seed, policy))
    require(runs.keys() == expected, "condition matrix")
    for key, rows in runs.items():
        kind, cap, length, seed, policy = key
        phases = [("warmup", 0), ("scan", 0)] + [("post", i) for i in range(1, 5)]
        require([(r["phase"], r["pass"]) for r in rows] == phases, (key, "phase order"))
        trace = [r["ids"] for r in rows]
        require(paired.setdefault(key[:-1], trace) == trace, (key, "paired traces"))
        start = 0
        lru = []
        for row in rows:
            ids = [int(x) for x in row["ids"].split(";") if x]
            require(row["start"] == start and row["requests"] == len(ids), (key, "offset"))
            start += len(ids)
            if row["phase"] == "warmup":
                require(ids == HOT * 2 and row["misses"] == 12, (key, "warmup"))
            elif row["phase"] == "scan":
                require(ids == list(range(1000, 1000 + length)) and row["misses"] == length,
                        (key, "compulsory scan misses"))
            elif kind == "shuffled":
                require(sorted(ids) == HOT, (key, "permutation"))
                require(permutations.setdefault((seed, row["pass"]), ids) == ids, (key, "seed"))
            else:
                require(ids == (HOT if kind == "ordered" else list(range(100, 112))), (key, "post"))
            require(0 <= row["misses"] <= len(ids) and 0 <= row["old_hot_end"] <= 12
                    and 0 <= row["resident_end"] <= cap and 0 <= row["ghosts_end"] <= cap,
                    (key, "bounds"))
            if policy == "LRU":
                misses = 0
                for page in ids:
                    if page in lru:
                        lru.remove(page)
                    else:
                        misses += 1
                    lru.append(page)
                    lru = lru[-cap:]
                require(misses == row["misses"] and sum(x in HOT for x in lru) == row["old_hot_end"],
                        (key, "independent LRU replay"))
            else:
                require(0 <= row["p_end"] <= cap and
                        0 <= row["p_changes"] <= row["b1_matches"] + row["b2_matches"] <= row["misses"],
                        (key, "ghost accounting"))
                if policy == "Fixed0":
                    require(row["p_end"] == row["p_changes"] == 0, (key, "fixed target"))
        require(start == 72 + length, (key, "window totals"))
        if policy == "LRU":
            absent = min(12, max(0, 12 + length - cap))
            require(rows[1]["old_hot_end"] == 12 - absent, (key, "LRU threshold"))
            if kind == "ordered":
                require(rows[2]["misses"] == (12 if absent else 0), (key, "ordered prediction"))
        if kind == "shift":
            require(rows[2]["misses"] == 12, (key, "new pages"))
            if cap == 64:
                require(sum(r["misses"] for r in rows[3:]) == 0, (key, "both sets fit"))
        post = [r["misses"] for r in rows[2:]]
        if kind != "shift" and policy != "LRU":
            require(rows[1]["old_hot_end"] == 12 and sum(post) == 0, (key, "scan retention"))
            require(all(r["p_changes"] == r["b1_matches"] == r["b2_matches"] == 0 for r in rows),
                    (key, "no ghost feedback during scan or return"))
        if kind == "shift" and cap == 16:
            extra = {"LRU": 0, "ARC": 10, "Fixed0": 12}[policy]
            require(post == [12, extra, 0, 0], (key, "shift regression"))
            if policy != "LRU":
                require(rows[3]["b1_matches"] == extra and rows[3]["b2_matches"] == 0
                        and rows[3]["p_end"] == (16 if policy == "ARC" else 0),
                        (key, "shift feedback"))
        if kind == "shuffled" and policy == "LRU" and length == cap - 11:
            # With one page absent, the next miss is the oldest unrequested page.
            order = list(map(int, rows[2]["ids"].split(";")))
            positions = [order.index(i) for i in HOT]
            records = sum(x == max(positions[:i+1]) for i, x in enumerate(positions))
            require(post == [records, 0, 0, 0], (key, "permutation prediction"))
    return runs


def summarize(runs, folder):
    with (folder / "summary.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["scenario", "capacity", "scan_length", "seed", "policy", "requests",
                         "hit_rate", "retained_before_post", "pass1", "pass2", "pass3", "pass4",
                         "post_misses", "p_changes", "peak_window_end_ghosts"])
        for key, rows in runs.items():
            total = sum(r["requests"] for r in rows)
            rate = 1 - sum(r["misses"] for r in rows) / total
            post = [r["misses"] for r in rows[2:]]
            changes = "NA" if key[-1] == "LRU" else sum(r["p_changes"] for r in rows)
            writer.writerow([*key, total, f"{rate:.6f}", rows[1]["old_hot_end"], *post, sum(post),
                             changes, max(r["ghosts_end"] for r in rows)])
    for c in (16, 64):
        values = [runs["shuffled", c, c-11, seed, "LRU"][2]["misses"] for seed in range(1, 11)]
        print(f"c={c}, one over slack: LRU shuffled mean {mean(values)}, range {min(values)}–{max(values)}")
        for policy in POLICIES:
            print(f"c={c}, shift, {policy}:", [r["misses"] for r in runs["shift", c, 0, 0, policy][2:]])


if __name__ == "__main__":
    if sys.argv[1:] == ["--check-study"]:
        check_study(sys.stdin)
        print("PASS: 134 matched traces, 402 policy runs, six windows each")
    else:
        folder = Path(sys.argv[1])
        baseline = check_baseline(folder)
        with (folder / "events.csv").open(newline="") as stream:
            runs = check_study(stream)
        summarize(runs, folder)
        print("PASS: all 48 baseline rows match except timing. All 402 controlled runs checked.")
        for name in ("locality", "scan", "uniform", "shift"):
            for policy in POLICIES[:2]:
                group = [r for r in baseline if r["capacity"] == "16"
                         and r["policy"] == policy and r["workload"] == name]
                print(name, policy, "c=16, median of seed medians (ns/request)",
                      median(float(r["median_ns"]) for r in group))
