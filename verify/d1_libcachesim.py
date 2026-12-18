"""D1: cross-check LRU and ARC (and Belady, used by D2) against libCacheSim.

Exact counts come from verify/lcs_driver.c (libCacheSim's own LRU.c / ARC.c / Belady.c
through cache->get(), no warmup, object sizes ignored). The stock `cachesim` binary is
also run at 524,288 and its printed 4-decimal miss ratio must agree with the exact count.
PASS requires libCacheSim LRU == accepted LRU at every capacity (947,330 at 524,288).
The ARC comparison is reported, not asserted: equality with one of our modes is a
finding about which mode libCacheSim implements.
"""
import re
import subprocess
import sys

from vlib import (BIG, BIN, CAPACITIES, LCS_COMMIT, LCS_DIR, OUT, REQUESTS, S1_IDS, SCR, WINDOW,
                  emit, measured_summary, measured_windows, need_prepared, rel, rows, run, sha256,
                  write_csv, write_json)

ORACLE = SCR / "S1.oracleGeneral"
ARC_C = "libCacheSim/cache/eviction/ARC.c"

# Read from the pinned source; each claim cites file:line at LCS_COMMIT.
ARC_P_RULE = {
    "p_type": f"double ({ARC_C}:48 `double p;`); header comment {ARC_C}:6-9 says it was changed "
              "from int to float to match trauzti/cache ARC.py",
    "b1_hit": f"{ARC_C}:257-259: delta = MAX((double)|B2| / |B1|, 1); p = MIN(p + delta, c). "
              "|B1| still includes the requested ghost (removed at line 260-261, after the update)",
    "b2_hit": f"{ARC_C}:266-268: delta = MAX((double)|B1| / |B2|, 1); p = MAX(p - delta, 0)",
    "rounding": "none: the ratio is an unrounded double division, i.e. our Fractional rule, not Integer",
    "replace": f"{ARC_C}:531-543 (and the non-mutating twin 437-449): evict T1's LRU to B1 if "
               "(|T1| > 0 and (|T1| > p or (|T1| == p and x in B2))) or |T2| == 0, else T2's LRU to B2",
}
STRUCTURAL = [
    f"REPLACE has an extra disjunct `|T2| == 0` ({ARC_C}:441,535). Fig. 4 has none. With unit "
    "sizes it never changes the victim: REPLACE runs only with the cache full, and |T2| = 0 then "
    "means |T1| = c; a B1 hit is impossible (|T1|+|B1| <= c), and after a B2 hit p <= c-1 < |T1|, "
    "so T1 is chosen anyway.",
    f"Case IV.A tests |T1|+|B1|+size > c and |B1| > 0 ({ARC_C}:553-562,574-590) instead of "
    "|L1| = c and |T1| < c; identical for unit sizes.",
    f"Case IV.B deletes B2's LRU when total >= 2c and |B2| > 0 ({ARC_C}:594-601); REPLACE then runs "
    "whenever an eviction is needed, which cache_get_base triggers only when the cache is full "
    "(libCacheSim/cache/cache.c:321-325), not on total >= c. Identical for unit sizes because ghosts "
    "exist only after the cache first fills.",
    f"A ghost hit deletes the ghost entry ({ARC_C}:260-273), evicts via REPLACE ({ARC_C}:374-376) and "
    f"inserts a fresh object at T2's MRU ({ARC_C}:321-330); Fig. 4 runs REPLACE and then moves x "
    "from B1/B2 to T2. Same resulting lists.",
    "Size accounting is in bytes (obj_size + metadata); with --ignore-obj-size every size is 1 and "
    "obj_md_size is 0, so byte sizes equal page counts.",
]


def driver(path, kind, algo, cap):
    out = rows(run([BIN / "lcs_driver", path, kind, algo, cap, WINDOW]))
    total = [r for r in out if r["window"] == "-1"][0]
    if int(total["requests"]) != REQUESTS:
        raise RuntimeError(f"libCacheSim read {total['requests']} requests, expected {REQUESTS}")
    return int(total["hits"]), [int(r["hits"]) for r in out if r["window"] != "-1"]


def stock_cachesim(trace, kind, algos):
    exe = LCS_DIR / "_build" / "bin" / "cachesim"
    r = subprocess.run([str(exe), str(trace), kind, algos, str(BIG), "--ignore-obj-size", "1",
                        "--num-thread", "2", "-o", str(SCR / "cachesim.result")],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"cachesim exited {r.returncode}: {r.stderr[-300:]}")
    found = {}
    for line in r.stdout.splitlines():
        m = re.search(r" (\w+) cache size +(\d+), +(\d+) req, miss ratio ([0-9.]+)", line)
        if m:
            found[m.group(1)] = dict(capacity=int(m.group(2)), requests=int(m.group(3)),
                                     printed_miss_ratio=m.group(4))
    return found


def main():
    need_prepared()
    head = run(["git", "-C", LCS_DIR, "rev-parse", "HEAD"]).strip()
    if head != LCS_COMMIT:
        return emit("D1", "FAIL", f"libCacheSim checkout is at {head}, pinned {LCS_COMMIT}")
    if not ORACLE.exists():
        tmp = ORACLE.with_suffix(".tmp")
        run([LCS_DIR / "_build" / "bin" / "traceConv", S1_IDS, "txt",
             "--output-format=oracleGeneral", "-o", tmp, "--ignore-obj-size", "1"])
        tmp.replace(ORACLE)
    summary = measured_summary()
    table, windows = [], []
    lru_ok = True
    for cap in CAPACITIES:
        lru, lru_w = driver(S1_IDS, "txt", "lru", cap)
        arc, arc_w = driver(S1_IDS, "txt", "arc", cap)
        bel, _ = driver(ORACLE, "oracleGeneral", "belady", cap)
        ours = {p: int(summary[(p, cap)]["hits"]) for p in ("LRU", "Integer", "Fractional")}
        lru_ok &= lru == ours["LRU"]
        table.append(dict(capacity=cap, lcs_lru=lru, our_lru=ours["LRU"], lcs_arc=arc,
                          our_integer=ours["Integer"], our_fractional=ours["Fractional"],
                          lcs_arc_minus_integer=arc - ours["Integer"],
                          lcs_arc_minus_fractional=arc - ours["Fractional"], lcs_belady=bel))
        if cap == BIG:
            frac_w = [int(r["hits"]) for r in measured_windows("Fractional", cap)]
            int_w = [int(r["hits"]) for r in measured_windows("Integer", cap)]
            our_lru_w = [int(r["hits"]) for r in measured_windows("LRU", cap)]
            for i, (a, b, c, d, e) in enumerate(zip(lru_w, our_lru_w, arc_w, frac_w, int_w), 1):
                windows.append(dict(window=i, lcs_lru=a, our_lru=b, lcs_arc=c, our_fractional=d,
                                    our_integer=e))
    write_csv(OUT / "d1_libcachesim.csv", table)
    write_csv(OUT / "d1_windows_524288.csv", windows)
    stock = stock_cachesim(S1_IDS, "txt", "lru,arc")
    stock.update(stock_cachesim(ORACLE, "oracleGeneral", "belady"))
    big = [t for t in table if t["capacity"] == BIG][0]
    exact = {"LRU": big["lcs_lru"], "ARC": big["lcs_arc"], "Belady": big["lcs_belady"]}
    rounding_ok = True
    for name, info in stock.items():
        ratio = 1 - exact[name] / REQUESTS
        info["exact_miss_ratio"] = round(ratio, 10)
        info["hits_implied_by_printed_ratio"] = round(REQUESTS * (1 - float(info["printed_miss_ratio"])))
        info["printed_agrees_with_exact"] = abs(ratio - float(info["printed_miss_ratio"])) <= 0.00005
        rounding_ok &= info["printed_agrees_with_exact"] and info["requests"] == REQUESTS
    arc_eq_frac = all(t["lcs_arc_minus_fractional"] == 0 for t in table)
    win_lru_eq = all(w["lcs_lru"] == w["our_lru"] for w in windows)
    win_arc_eq = all(w["lcs_arc"] == w["our_fractional"] for w in windows)
    write_json(OUT / "d1.json", {
        "libcachesim": {"repository": "https://github.com/1a1a11a/libCacheSim", "commit": head,
                        "checkout": rel(LCS_DIR),
                        "build": "cmake -G Ninja -B _build -DENABLE_TESTS=OFF -DCMAKE_BUILD_TYPE=Release; "
                                 "ninja -C _build cachesim traceConv"},
        "trace": {"txt": "S1 page ids, one per line (verify/out/scratch/S1.ids.txt)",
                  "oracle": "traceConv S1.ids.txt txt --output-format=oracleGeneral --ignore-obj-size 1",
                  "oracle_sha256": sha256(ORACLE)},
        "settings": "unit object size (--ignore-obj-size 1 / reader ignore_obj_size), no warmup, "
                    "hashpower 24, cold start",
        "exact_hits_by_capacity": table,
        "stock_cachesim_at_524288": stock,
        "checks": {"lru_equal_all_capacities": lru_ok, "arc_equals_our_fractional_all_capacities": arc_eq_frac,
                   "per_window_lru_equal_524288": win_lru_eq, "per_window_arc_equals_fractional_524288": win_arc_eq,
                   "printed_ratios_consistent": rounding_ok},
        "arc_p_update": ARC_P_RULE,
        "structural_differences_from_fig4": STRUCTURAL,
    })
    ev = (f"commit {head[:12]}; LRU {big['lcs_lru']:,} vs ours {big['our_lru']:,} at 524288 "
          f"({'7/7 capacities equal' if lru_ok else 'MISMATCH'}); libCacheSim ARC {big['lcs_arc']:,} = "
          f"Integer{big['lcs_arc_minus_integer']:+,} / Fractional{big['lcs_arc_minus_fractional']:+,}"
          f" ({'equals Fractional at 7/7 capacities and 40/40 windows' if arc_eq_frac and win_arc_eq else 'differs from Fractional'});"
          f" Belady {big['lcs_belady']:,}; printed ratios {'consistent' if rounding_ok else 'INCONSISTENT'}")
    if not (lru_ok and win_lru_eq and rounding_ok):
        return emit("D1", "FAIL", ev)
    return emit("D1", "PASS" if arc_eq_frac and win_arc_eq else "FINDING", ev)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # build/conversion failures are findings, recorded and reported
        write_json(OUT / "d1.json", {"error": str(e), "commit": LCS_COMMIT})
        sys.exit(emit("D1", "FINDING", f"libCacheSim cross-check could not run: {e}"))
