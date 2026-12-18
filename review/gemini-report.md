# Independent Verification Report (Gemini 4 Hydrogen)

Reviewed repository: `~/projects/arc-vs-lru-experiments-review` (frozen copy matching `~/projects/arc-vs-lru-review-manifest.sha256`).

## 1. Verdict Table

| Check | Command | Result | Status |
|---|---|---|---|
| Dataset SHA-256 | `sha256sum ~/.cache/cs375/S1.lis.zst` | `33f788b6ea8cdd756e36a420c35ff620223c0d53dadab502e3bed765f2835c74` (exit 0) | PASS |
| Baseline checks | `make -C experiments check` | `./test` PASS (840,000 req/variant); `test_trace.py` 5/5 OK; `./study \| analyze.py --check-study` PASS (134 traces, 402 runs) (exit 0) | PASS |
| Full deterministic suite (D1–D7) | `make verify-deterministic` | D1–D7 all `PASS`; `verify/out/results.csv` unchanged vs pre-run copy (exit 0) | PASS |
| Re-derive CSV counts | Python sum over `experiments/measured/s1-windows.csv` vs `s1-summary.csv` at `c=524288` | LRU `947,330` (`23.71%`), Integer `1,326,566` (`33.20%`), Fractional `1,335,588` (`33.43%`), Fixed0 `1,371,602` (`34.33%`); diff `9,022` total, `7,118` in windows 20–22, `8,974` in windows 15–22 (exit 0) | PASS |
| New mutant `n1_tie_trunc_p` | `lists[T1].size() == static_cast<std::size_t>(p)` | `make check` killed (`./test`), `difftest` killed (`MISMATCH random12 c=5 Fractional request 81 id=16`), `props` survived | PASS (caught) |
| New mutant `n2_id_uint16` | `using Id = std::uint16_t;` | `make check` killed (compile error in `test.cpp`), `difftest` survived, `props` survived | PASS (compile-caught) |
| New mutant `n3_cap_uint8` | `const std::uint8_t c;` | `make check` survived, `difftest` survived, `props` survived | FINDING (gap) |
| New mutant `n4_adaptive_frac` | `Adaptive = Fractional` in `experiments/cache.hpp:58` | `make check` survived, `difftest` survived, `props` survived | FINDING (gap) |
| Review copy integrity | `sha256sum -c --quiet ~/projects/arc-vs-lru-review-manifest.sha256` | Exit 0, no output | PASS |

---

## 2. Recomputed S1 Counts (`experiments/measured/*.csv`, `capacity = 524,288`)

Summing all 40 windows per policy in `experiments/measured/s1-windows.csv` matches `experiments/measured/s1-summary.csv` identically (`3,995,316` requests per policy):
- `LRU`: `947,330` hits (`23.71%`, `0.237110`)
- `Integer`: `1,326,566` hits (`33.20%`, `0.332030`)
- `Fractional`: `1,335,588` hits (`33.43%`, `0.334288`)
- `Fixed0`: `1,371,602` hits (`34.33%`, `0.343303`)
- `Fractional - Integer`: `9,022` hits overall; `7,118` hits in windows 20–22 (`+2,750`, `+2,510`, `+1,858`); `8,974` hits in windows 15–22.

---

## 3. Independence Audit (D1–D7)

- **Truly independent of `experiments/cache.hpp`:**
  - **D1 (`verify/d1_libcachesim.py`, `verify/lcs_driver.c`):** External C implementations (`libCacheSim` `LRU.c`, `ARC.c`, `Belady.c` at `7f5efb5930dd`). Covers `LRU` and `Fractional` ARC (7/7 capacities, 40/40 windows), plus `Belady`. Caveats: does not validate `Integer` or `FixedZero`, and `ARC.c:6-9` notes its `p` update was switched from `int` to float/double to match `trauzti/cache ARC.py`, so both implementations share the unrounded Fig. 4 interpretation.
  - **D2 (`verify/d2_bounds.py`, `verify/opt.cpp`):** `verify/opt.cpp` is an independent next-use max-heap and matches `libCacheSim` `Belady.c` at 7/7 capacities (`2,357,743` = `59.01%` at `524,288`). Caveat: the `hits <= OPT <= ceiling` check is a weak oracle and would pass for any buggy cache scoring below OPT.
  - **D3 (`verify/d3_lru_stack.py`, `verify/stackdist.cpp`):** Independent one-pass Mattson stack-distance Fenwick tree matching all 7 LRU capacities and 280 per-window counts. Covers LRU only.
- **Dependent on `experiments/cache.hpp` or same-author oracles (would pass even if `cache.hpp` ARC logic were wrong):**
  - **D4 (`verify/d4_metamorphic.py`, `verify/inclusion.cpp`):** Links `cache.hpp` (`inclusion.cpp`) and `experiments/trace_replay.cpp`. Checks internal consistency (LRU inclusion, ID-relabelling invariance, prefix-window additivity). Would pass with wrong ARC logic as long as deterministic and ID-agnostic.
  - **D5 (`verify/d5_props.py`, `verify/props.cpp`):** Links `cache.hpp`. Checks structural invariants and Integer/Fractional lockstep before non-integral ratios. Not a semantic oracle (D6 shows it misses 8/20 mutants, and it also missed `n1_tie_trunc_p`).
  - **D6 (`verify/d6_mutants.py`, `verify/mutants.sh`):** Runs `make check` (`experiments/test.cpp` against same-author `experiments/reference.hpp`), `review-page/difftest.mjs` (against same-author `review-page/page/arc.js`), and `verify/props.cpp`. Shows test sensitivity on `c <= 64`, not independent semantic correctness; a shared bug in `cache.hpp`, `reference.hpp`, and `arc.js` (or a bug triggered only at `c > 64`) passes.
  - **D7 (`verify/d7_divergence.py`, `verify/divergence.cpp`):** Links `cache.hpp` and compares its own `Observer` view against `cache.hpp`'s API and `experiments/measured/s1-windows.csv` (itself generated from `cache.hpp`). Would pass if `cache.hpp` and `s1-windows.csv` shared the same bug.

---

## 4. Adversarial New Mutants

Tested on scratch copies of `experiments/` against `make check`, `review-page/difftest.mjs`, and `verify/props.cpp`:
1. `n1_tie_trunc_p` (`experiments/cache.hpp:98`: `lists[T1].size() == static_cast<std::size_t>(p)`): **killed** by `make check` (`./test`) and `difftest.mjs` (`MISMATCH random12 c=5 Fractional request 81 id=16`); survived `props.cpp`.
2. `n2_id_uint16` (`experiments/cache.hpp:11`: `using Id = std::uint16_t;`): **killed** at compile time by `make check` (`test.cpp` passes `std::vector<int>`); survived `difftest.mjs` and `props.cpp`.
3. `n3_cap_uint8` (`experiments/cache.hpp:67`: `const std::uint8_t c;`): **survived all three** (`make check`, `difftest.mjs`, `props.cpp`), because every test in D6 uses `c <= 64`. On S1 (`c = 4096..524288`), `c` wraps modulo 256 (`524288 -> 0`, throwing `capacity must be positive`).
4. `n4_adaptive_frac` (`experiments/cache.hpp:58`: `Adaptive = Fractional`): **survived all three** (`make check`, `difftest.mjs`, `props.cpp`), because no test exercises `ARC::Tuning::Adaptive`.

---

## 5. `experiments/cache.hpp` Line-by-Line Audit vs. Megiddo & Modha Fig. 4

- **Literal paper rule:** `ARC::Tuning::Fractional` (`experiments/cache.hpp:92`) implements Fig. 4 literally: unrounded `delta = max(1, |other|/|own|)` and real-valued `p` (`double`), matching `libCacheSim/cache/eviction/ARC.c:257-268`.
- **Intentional mode deviations:**
  - `ARC::Tuning::Integer` (`experiments/cache.hpp:93`) uses integer division `other / own` before `std::max(1.0, ratio)`, deviating from Fig. 4.
  - `ARC::Tuning::FixedZero` (`experiments/cache.hpp:88-89`) returns early from `adjust_target`, keeping `p = 0` (Fig. 4 with adaptation disabled, i.e., `FRC_0` in §IV.B).
- **Cases I–IV & REPLACE (`experiments/cache.hpp:97-144`):**
  - Case I (`part == T1 || part == T2`, lines 120–123): moves `id` to MRU of `T2`, returns `true`. Exact match.
  - Case II (`part == B1`) & Case III (`part == B2`, lines 124–127): calls `adjust_target(part)` while `id` is still in `B1`/`B2` (so `own` includes `id`), then `replace(part == B2)`, then moves `id` to MRU of `T2`, returns `false`. Exact match.
  - `replace(from_b2)` (lines 97–104): `!lists[T1].empty() && (lists[T1].size() > p || (from_b2 && lists[T1].size() == p))` moves `T1` LRU to `B1`, else `assert(!lists[T2].empty())` and moves `T2` LRU to `B2`. Exact match to Fig. 4 (`assert` is a non-functional guard).
  - Case IV.A (`l1 == c`, lines 131–136): if `|T1| < c`, `erase_lru(B1)` + `replace(false)`; else `erase_lru(T1)`. Exact match.
  - Case IV.B (`l1 < c && total >= c`, lines 137–141): tests `total == 2 * c` instead of Fig. 4's `total >= 2c` (equivalent since `total` starts at 0 and increases by at most 1 before eviction), then `replace(false)`. Exact match.
  - Note on `experiments/reference.hpp:69-79`: restructures Case IV around `|T1| + |T2| == c`, `|T1| == c`, `|T1| + |B1| == c`, `|B1| + |B2| == c`, which is equivalent when starting from empty with unit page sizes.

---

## 6. Why Fixed0 (`34.33%`) Exceeds Paper Table VIII Offline FRC (`34.00%`)

- **What D1 and D2 establish:** D1 (`libCacheSim`) proves our S1 trace (`S1.lis.zst`), cold-start unit-page setup, and Fig. 4 transitions match Table VIII's published LRU (`23.71%` = `947,330` hits) and ARC (`33.43%` = `1,335,588` hits, 0-hit diff across all 7 sizes and 40 windows) exactly. D2 confirms `Fixed0` (`1,371,602` = `34.33%`) is well below `OPT(demand)` (`59.01%`) and the compulsory ceiling (`67.22%`).
- **Most likely explanation:** Megiddo & Modha (§V.G, Table VIII) report "best fixed, offline choice of the parameter `p`" without specifying the candidate grid searched for `c = 524,288`. Under `Fixed0` (`p = 0`), `T1` holds at most 1 page after warm-up, acting as a strict one-hit filter feeding `T2` with a `2c` ghost directory. If the paper's offline sweep tested a coarse grid (e.g., fractions `k * c / 16` or powers of 2, or excluded `p = 0` to keep a non-empty `T1` quota `p > 0`), it would miss `p = 0` and peak around `34.00%`. (A secondary possibility is a subtle difference between their §IV.A `FRC_p` implementation at `p = 0` and Fig. 4 with adaptation disabled.)
- **One confirming experiment (not run):** Sweep `Fixed(p)` (constant `p`, no adaptation, using `cache.hpp`'s `replace` logic) on `S1` at `c = 524,288` over `p = 0` and a coarse/fine positive grid (e.g., `p = 1, 2, ..., c/64, c/32, c/16, ...`) to check whether hit rate drops from `34.33%` at `p = 0` through `~34.00%` at `p > 0`.

---

## 7. Why Fractional ARC Gains in Windows 15–22

In windows 1–14 neither mode sees a `B2` hit, so `p` is identical; the first divergence occurs in window 15 (request `1,422,648`) on a `B2` hit with `|B1|/|B2| = 350,213/513 ≈ 682.68`, where `Fractional` lowers `p` by `682.68` vs `682` (`verify/out/divergence_first.json`). That fractional step keeps `mean_p_frac` strictly below `mean_p_int` across windows 15–22 (gap peaking at `21,929` pages in window 21, `verify/out/divergence_windows.csv`). Because `p` is smaller, `Fractional` shifts `10,944` evictions from `T2` to `T1` (`evict_T2`: `136,289` vs `147,233`; `evict_T1`: `379,429` vs `377,459`), retaining reused pages in `T2` for `+9,660` more `t2_hits` (`275,200` vs `265,540`) and `-9,660` fewer `b2_hits` (`51,340` vs `61,000`). This costs only `686` fewer `t1_hits` (`9,082` vs `9,768`), yielding a net gain of `8,974` hits in windows 15–22 (`7,118` of them in windows 20–22).

---

## 8. Findings Ranked by Severity

- **P0:** None. All seven checks in `verify/` and `experiments/` pass, and D1/D3 independently confirm the core `LRU` and `Fractional` ARC S1 results.
- **P1 — D6 mutation suite misses capacity-narrowing and unused-enum bugs (`verify/mutants.sh`, `experiments/cache.hpp:58,67`):** `n3_cap_uint8` (`uint8_t c`) and `n4_adaptive_frac` (`Adaptive = Fractional`) both survive `make check`, `difftest.mjs`, and `props.cpp`, because D6 never exercises `c > 64` or `Tuning::Adaptive`.
- **P1 — Integer mode has no external oracle (`experiments/cache.hpp:93`, `verify/d1_libcachesim.py`):** D1 validates `LRU` and `Fractional` ARC against `libCacheSim`, and `Integer` only differs from `Fractional` via integer division `other / own`; however, `Integer` itself is checked only against same-author `reference.hpp` / `arc.js` and lockstep up to non-integral ratios (`D5`).
- **P2 — `D4(b)` measured-window reproduction covers 2 of 7 capacities (`verify/d4_metamorphic.py:60-78`):** `d4_metamorphic.py` checks `trace_replay` against `s1-windows.csv` at `4096` and `524288` only (though D1 covers all 7 capacities for `LRU` and `Fractional`).
