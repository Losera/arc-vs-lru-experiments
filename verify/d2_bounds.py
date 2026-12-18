"""D2: compulsory-miss ceiling and offline-optimal (Belady/OPT) bounds.

OPT comes from two implementations: libCacheSim's Belady.c (via D1's d1.json) and
verify/opt.cpp (own next-use heap, no shared code with cache.hpp or libCacheSim).
PASS iff they agree exactly at every capacity D1 ran and, at every capacity,
every policy's hits <= OPT(demand) <= ceiling = requests - distinct.
"""
import json
import sys

from vlib import (BIG, BIN, CAPACITIES, DISTINCT, OUT, REQUESTS, S1_LIS, emit, measured_summary,
                  need_prepared, rows, run, write_csv, write_json)


def main():
    need_prepared()
    ours = rows(run([BIN / "opt", S1_LIS, ",".join(map(str, CAPACITIES))]))
    write_csv(OUT / "d2_opt.csv", ours)
    demand = {int(r["capacity"]): int(r["hits"]) for r in ours if r["variant"] == "demand"}
    bypass = {int(r["capacity"]): int(r["hits"]) for r in ours if r["variant"] == "bypass"}
    d1 = json.loads((OUT / "d1.json").read_text())
    lcs = {t["capacity"]: t["lcs_belady"] for t in d1.get("exact_hits_by_capacity", [])}
    ceiling = REQUESTS - DISTINCT
    summary = measured_summary()
    bounds, ok = [], True
    for cap in CAPACITIES:
        for (policy, c), r in summary.items():
            if c != cap:
                continue
            hits = int(r["hits"])
            holds = hits <= demand[cap] <= ceiling
            ok &= holds
            bounds.append(dict(capacity=cap, policy=policy, hits=hits, opt_demand=demand[cap],
                               ceiling=ceiling, hits_over_opt=round(hits / demand[cap], 6),
                               bound_holds=holds))
    write_csv(OUT / "d2_bounds.csv", bounds)
    agree = {cap: lcs.get(cap) == demand[cap] for cap in CAPACITIES}
    agree_all = bool(lcs) and all(agree[c] for c in lcs)
    big = {r["policy"]: int(r["hits"]) for (p, c), r in summary.items() if c == BIG}
    write_json(OUT / "d2.json", {
        "requests": REQUESTS, "distinct": DISTINCT, "ceiling_hits": ceiling,
        "ceiling_hit_ratio": round(ceiling / REQUESTS, 6),
        "opt_demand_hits": demand, "opt_bypass_hits": bypass, "libcachesim_belady_hits": lcs,
        "libcachesim_belady_model": "demand paging: every miss is inserted and the resident page "
                                    "with the farthest next access is evicted (Belady.c find/insert/"
                                    "evict; max-heap on next_access_vtime)",
        "agreement_by_capacity": agree, "bounds_hold_all": ok,
        "hit_ratio_percent_at_524288": {k: round(100 * v / REQUESTS, 2) for k, v in
                                        {**big, "OPT": demand[BIG], "ceiling": ceiling}.items()},
    })
    ev = (f"OPT@524288 ours {demand[BIG]:,} vs libCacheSim {lcs.get(BIG, 'missing'):,} "
          f"({sum(agree[c] for c in lcs)}/{len(lcs)} capacities equal); ceiling {ceiling:,} "
          f"({100 * ceiling / REQUESTS:.2f}%); OPT {100 * demand[BIG] / REQUESTS:.2f}%; "
          f"Fixed0 {big['Fixed0']:,} <= OPT; bounds hold for {sum(b['bound_holds'] for b in bounds)}/{len(bounds)} rows")
    if not lcs:
        return emit("D2", "FINDING", "libCacheSim Belady unavailable (see d1.json); " + ev)
    return emit("D2", "PASS" if agree_all and ok else "FAIL", ev)


if __name__ == "__main__":
    sys.exit(main())
