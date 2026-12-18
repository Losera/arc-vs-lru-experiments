"""D7: where Fractional ARC gains on Integer ARC at 524,288 pages (verify/divergence.cpp).

PASS iff sum(frac_only_hits - int_only_hits) == 9,022, every per-window hit count equals
experiments/measured/s1-windows.csv for both modes, and the observer saw no anomaly.
B1/B2 ghost-hit counts are also compared with the accepted b1_matches/b2_matches.
"""
import json
import sys

from vlib import BIG, BIN, OUT, S1_LIS, WINDOW, emit, measured_windows, need_prepared, read_csv, run

EXPECTED_NET = 9022


def main():
    need_prepared()
    csv_path, json_path = OUT / "divergence_windows.csv", OUT / "divergence_first.json"
    run([BIN / "divergence", S1_LIS, BIG, WINDOW, csv_path, json_path])
    d = read_csv(csv_path)
    first = json.loads(json_path.read_text())
    m_int, m_frac = measured_windows("Integer", BIG), measured_windows("Fractional", BIG)
    hits_ok = (len(d) == len(m_int) == len(m_frac) and
               all(int(w["hits_int"]) == int(a["hits"]) and int(w["hits_frac"]) == int(b["hits"])
                   for w, a, b in zip(d, m_int, m_frac)))
    ghosts_ok = all(int(w["b1_hits_int"]) == int(a["b1_matches"]) and int(w["b2_hits_int"]) == int(a["b2_matches"])
                    and int(w["b1_hits_frac"]) == int(b["b1_matches"]) and int(w["b2_hits_frac"]) == int(b["b2_matches"])
                    for w, a, b in zip(d, m_int, m_frac))
    net = sum(int(w["frac_only_hits"]) - int(w["int_only_hits"]) for w in d)
    w2022 = sum(int(w["frac_only_hits"]) - int(w["int_only_hits"]) for w in d if 20 <= int(w["window"]) <= 22)
    w1522 = sum(int(w["frac_only_hits"]) - int(w["int_only_hits"]) for w in d if 15 <= int(w["window"]) <= 22)
    anomalies = sum(first["observer_anomalies"].values())
    fp, fh = first["first_p_divergence"], first["first_hit_divergence"]
    ev = (f"net frac-int {net:,} (frac-only {first['frac_only_hits']:,}, int-only {first['int_only_hits']:,}); "
          f"windows 20-22 {w2022:,}, 15-22 {w1522:,}; per-window hits match s1-windows: {hits_ok}; "
          f"ghost counts match: {ghosts_ok}; first p divergence request {fp['request']:,} (window {fp['window']}), "
          f"first hit divergence {fh['request']:,} (window {fh['window']}); observer anomalies {anomalies}; "
          f"compulsory misses {first['compulsory_misses']:,}")
    ok = net == EXPECTED_NET and hits_ok and anomalies == 0
    return emit("D7", "PASS" if ok else "FAIL", ev + ("" if ghosts_ok else " (FINDING: ghost counts differ)"))


if __name__ == "__main__":
    sys.exit(main())
