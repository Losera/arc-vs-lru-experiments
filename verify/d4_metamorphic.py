"""D4: metamorphic relations on S1.

(a) LRU inclusion (cache.hpp's LRU, verify/inclusion.cpp): per request, a hit at a
    smaller capacity implies a hit at the next larger one. Expected violations: 0.
(b) Page-ID relabelling: a seeded random bijection (verify/relabel.cpp) streamed from
    the .zst into trace_replay; the CSV at 524288 (--fixed-zero) and 4096 (--fixed-zero)
    must be byte-identical to the unrelabelled replay.
(c) Prefix: replaying the first k*100000 requests as one window equals the sum of the
    first k window rows (hits, misses, p_changes, b1, b2) and their end state (p_end,
    resident_end, ghosts_end) equals window row k. k = 1, 20, 39; capacities 524288, 4096.
(d) ARC capacity monotonicity across the 7 capacities: observed, not asserted.
Also reported: the unrelabelled replay reproduces experiments/measured/s1-windows.csv.
"""
import subprocess
import sys

from vlib import (BIN, CAPACITIES, MEASURED, OUT, S1_LIS, S1_ZST, WINDOW, emit, measured_summary,
                  need_prepared, read_csv, rows, run, write_csv, write_json)

SEED = 20261217
REPLAY = BIN / "trace_replay"


def replay(cap, source=None, window=WINDOW, stdin_bytes=None):
    args = [str(REPLAY), "--input", str(source) if source else "-", "--capacity", str(cap),
            "--window", str(window), "--fixed-zero"]
    if stdin_bytes is not None:
        return subprocess.run(args, input=stdin_bytes, capture_output=True, check=True).stdout.decode()
    return run(args)


def relabelled_replay(cap):
    zstd = subprocess.Popen(["zstd", "-dcq", "--", str(S1_ZST)], stdout=subprocess.PIPE)
    rel = subprocess.Popen([str(BIN / "relabel"), str(SEED)], stdin=zstd.stdout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    zstd.stdout.close()
    rep = subprocess.Popen([str(REPLAY), "--input", "-", "--capacity", str(cap), "--window",
                            str(WINDOW), "--fixed-zero"], stdin=rel.stdout, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE)
    rel.stdout.close()
    out, err = rep.communicate()
    rel_err = rel.stderr.read().decode()
    if rep.wait() or rel.wait() or zstd.wait():
        raise RuntimeError(f"relabelled replay failed: {err.decode()} {rel_err}")
    return out.decode(), rel_err.strip()


def main():
    need_prepared()
    result = {}
    # (a)
    inc = rows(run([BIN / "inclusion", S1_LIS, ",".join(map(str, CAPACITIES))]))
    write_csv(OUT / "d4_inclusion.csv", inc)
    violations = sum(int(r["violations"]) for r in inc)
    result["a_lru_inclusion"] = {"pairs": len(inc), "violations": violations,
                                 "lru_hits_by_capacity": {r["small"]: int(r["hits_small"]) for r in inc} |
                                                         {inc[-1]["large"]: int(inc[-1]["hits_large"])}}
    # (b)
    plain, b_ok, b_detail, repro = {}, True, {}, {}
    for cap in (524288, 4096):
        plain[cap] = replay(cap, S1_LIS)
        relab, note = relabelled_replay(cap)
        same = relab == plain[cap]
        b_ok &= same
        b_detail[str(cap)] = {"identical": same, "rows": len(rows(plain[cap])), "relabel": note}
        # reproduction of the accepted per-window CSV (Fixed0 is only measured at 524288)
        got = rows(plain[cap])
        keys = ["policy", "capacity", "start", "requests", "hits", "misses", "resident_end",
                "ghosts_end", "p_end", "p_changes", "b1_matches", "b2_matches"]
        accepted = [r for r in read_csv(MEASURED / "s1-windows.csv")
                    if int(r["capacity"]) == cap]
        policies = {r["policy"] for r in accepted}
        mine = [r for r in got if r["policy"] in policies]
        repro[str(cap)] = {"rows_compared": len(accepted),
                           "identical": [[r[k] for k in keys] for r in mine] ==
                                        [[r[k] for k in keys] for r in accepted]}
    result["b_relabel"] = {"seed": SEED, "by_capacity": b_detail}
    result["reproduces_measured_windows"] = repro
    # (c)
    lines = S1_LIS.read_bytes().split(b"\n")
    c_ok, c_rows = True, []
    for cap in (524288, 4096):
        full = rows(plain[cap])
        for k in (1, 20, 39):
            prefix = b"\n".join(lines[:k * WINDOW]) + b"\n"
            single = rows(replay(cap, None, k * WINDOW, prefix))
            for r in single:
                group = [w for w in full if w["policy"] == r["policy"]][:k]
                summed = {f: sum(int(w[f]) for w in group) for f in ("hits", "misses")}
                if r["policy"] != "LRU":
                    summed |= {f: sum(int(w[f]) for w in group) for f in ("p_changes", "b1_matches", "b2_matches")}
                end_ok = all(r[f] == group[-1][f] for f in ("p_end", "resident_end", "ghosts_end"))
                sums_ok = all(int(r[f]) == v for f, v in summed.items())
                c_ok &= end_ok and sums_ok
                c_rows.append(dict(capacity=cap, k=k, policy=r["policy"], prefix_hits=int(r["hits"]),
                                   sum_window_hits=summed["hits"], sums_equal=sums_ok, end_state_equal=end_ok))
    write_csv(OUT / "d4_prefix.csv", c_rows)
    result["c_prefix"] = {"cases": len(c_rows), "all_equal": c_ok}
    # (d)
    summary = measured_summary()
    mono = {}
    for policy in ("LRU", "Integer", "Fractional"):
        hits = [int(summary[(policy, c)]["hits"]) for c in CAPACITIES]
        mono[policy] = {"hits": dict(zip(map(str, CAPACITIES), hits)),
                        "nondecreasing": all(a <= b for a, b in zip(hits, hits[1:]))}
    result["d_capacity_monotonicity_observed"] = mono
    write_json(OUT / "d4.json", result)
    ok = violations == 0 and b_ok and c_ok
    ev = (f"(a) {violations} inclusion violations over {len(inc)} capacity pairs; "
          f"(b) relabelled CSV identical at 524288 and 4096: {b_ok}; "
          f"(c) {sum(r['sums_equal'] and r['end_state_equal'] for r in c_rows)}/{len(c_rows)} prefix cases equal; "
          f"(d) observed monotone: " + ", ".join(f"{p} {'yes' if m['nondecreasing'] else 'NO'}" for p, m in mono.items())
          + f"; measured windows reproduced: {all(v['identical'] for v in repro.values())}")
    return emit("D4", "PASS" if ok else "FAIL", ev)


if __name__ == "__main__":
    sys.exit(main())
