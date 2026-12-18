"""D3: independent LRU via Mattson stack distances (verify/stackdist.cpp, no cache.hpp).

PASS iff the 7 total LRU hit counts equal experiments/measured/s1-summary.csv exactly.
The 280 per-window counts are also compared with s1-windows.csv and reported.
"""
import sys

from vlib import (BIN, CAPACITIES, OUT, S1_LIS, WINDOW, emit, measured_summary, measured_windows,
                  need_prepared, rows, run, write_csv)


def main():
    need_prepared()
    out = rows(run([BIN / "stackdist", S1_LIS, ",".join(map(str, CAPACITIES)), WINDOW]))
    summary = measured_summary()
    table, window_mismatch = [], 0
    for cap in CAPACITIES:
        total = int([r for r in out if int(r["capacity"]) == cap and r["window"] == "-1"][0]["hits"])
        accepted = int(summary[("LRU", cap)]["hits"])
        mine = [int(r["hits"]) for r in out if int(r["capacity"]) == cap and r["window"] != "-1"]
        theirs = [int(r["hits"]) for r in measured_windows("LRU", cap)]
        bad = sum(a != b for a, b in zip(mine, theirs)) + abs(len(mine) - len(theirs))
        window_mismatch += bad
        table.append(dict(capacity=cap, stack_distance_hits=total, accepted_lru_hits=accepted,
                          equal=total == accepted, windows_compared=len(theirs), window_mismatches=bad))
    write_csv(OUT / "d3_lru_stack.csv", table)
    equal = sum(t["equal"] for t in table)
    listing = ", ".join("%d:%s" % (t["capacity"], format(t["stack_distance_hits"], ",")) for t in table)
    ev = (f"{equal}/7 capacities equal ({listing}); "
          f"{window_mismatch} of 280 per-window counts differ")
    return emit("D3", "PASS" if equal == 7 else "FAIL", ev + ("" if not window_mismatch else " (FINDING)"))


if __name__ == "__main__":
    sys.exit(main())
