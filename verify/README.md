# Deterministic verification suite (D1–D7)

`make verify-deterministic` (from the repository root) runs every check. Each prints one line
`D<n> PASS|FAIL|FINDING: <evidence>` and writes small CSV/JSON files to `verify/out/`.
`verify/out/results.csv` collects the seven verdicts. Run one check with `make d3` (D2 reads
`verify/out/d1.json`, so run D1 first).

Needs: `~/.cache/cs375/S1.lis.zst` (SHA-256 `33f788b6…5c74`, checked first), g++/clang,
cmake, ninja, glib and zstd headers, python3, node. Nothing is built or written in
`experiments/`. Binaries, decompressed traces and mutant copies go to `verify/out/scratch/`
(gitignored). libCacheSim is cloned once into `~/.cache/arc-vs-lru/libCacheSim` and pinned
at `7f5efb5930ddb339cb72cc51ec31687b5ad172b2` (`verify/libcachesim.sh`). The suite does
not rely on anything in `/tmp`. The only temp use is `experiments/test_trace.py`'s own
TemporaryDirectory inside each mutant's `make check`. All seeds are fixed. Two consecutive runs gave byte-identical `verify/out/*.csv`
and `*.json` files. Timings go to `verify/out/scratch/timings.csv`, which is not compared.

Runtimes below are from a 16-core machine with libCacheSim already built. A full run takes
about 2 minutes. The first libCacheSim clone and build is extra and was not timed.

## The checks

**Independence** says whether a check could catch an error in `experiments/cache.hpp`
or would pass anyway because it shares that file's assumptions.

| Check | What it proves | Independence | Time |
|---|---|---|---|
| D1 libCacheSim | libCacheSim's own LRU.c / ARC.c / Belady.c, replayed through `cache->get()` by `lcs_driver.c` (exact counts, no warmup, unit sizes), match the accepted S1 results. LRU equals ours at 7/7 capacities and 40/40 windows. libCacheSim ARC equals our **Fractional** mode at 7/7 capacities and 40/40 windows (Integer is 9,022 lower at 524,288). The stock `cachesim` binary's printed 4-decimal miss ratio is consistent with the exact counts. | **Independent code** (other authors, C, own hash table and lists). It shares the reading of Fig. 4, and its header says its p rule was aligned with another ARC implementation. It validates Fractional only. Integer has no external implementation. | ~30 s |
| D2 bounds | ceiling = requests − distinct = 2,685,618 (67.22%). OPT (demand paging) from `verify/opt.cpp` equals libCacheSim Belady at 7/7 capacities (2,357,743 = 59.01% at 524,288). Every accepted policy's hits ≤ OPT ≤ ceiling (22/22 rows). | OPT: two independent implementations. The bound itself is weak: any cache that produced fewer hits than OPT would also pass. | 2 s |
| D3 Mattson LRU | One-pass stack distances (a Fenwick tree over time) give LRU hits for all 7 capacities. All equal `s1-summary.csv`, and all 280 per-window counts equal `s1-windows.csv`. | **Independent of cache.hpp** (a different algorithm). Covers LRU only. | <1 s |
| D4 metamorphic | (a) cache.hpp LRU inclusion: 0 violations across 6 capacity pairs. (b) Seeded random relabelling of all 1,309,698 page IDs gives a byte-identical replay CSV at 524,288 and 4,096 for all four modes. (c) Replaying a prefix as one window equals the sum of the first k window rows, and its end state equals row k (24/24 cases). (d) LRU, Integer and Fractional hits are nondecreasing in capacity (observed, not asserted). The unrelabelled replay also reproduces the accepted window rows. | Uses cache.hpp and trace_replay. It catches dependence on ID values or hashing and state lost at window boundaries. It **would pass with wrong ARC logic**. | ~25 s |
| D5 properties | `props.cpp`: 10,000 seeded cases (uniform, hot set + scan, alternating phases; c = 1–12). 23.1 M checked requests over Integer, Fractional and FixedZero found 0 violations of valid(), the size bounds, 0 ≤ p ≤ c, FixedZero p = 0, hit ⇔ resident, post-access list membership, resident = min(c, distinct seen), and the direction of p changes. Integer and Fractional are identical (hits, p and all four lists) on 3.9 M lockstep requests up to each case's first non-integral ghost ratio, and 4,671 cases are integral end to end. | Uses cache.hpp. The invariants come from the paper, but they are **not a semantic oracle**: D6 shows props misses 8 of 20 mutants. The lockstep part shows Integer and Fractional behave identically wherever the rounding has no effect. Combined with D1, this suggests (an inference, not a proof) that Integer's floor is the only part of Integer mode with no external check. | ~10 s |
| D6 mutation | `mutants.sh` applies 20 single-edit mutants plus a control to **copies** of experiments/ in scratch. On each it runs that copy's `make check` and `review-page/difftest.mjs` with a state_dump built from the mutant. Both suites kill 19/20. The only survivor is m18, which is equivalent (see below). `verify/out/mutants.csv` also lists which mutants props kills (12/20). | It tests the existing tests. Their oracles (`reference.hpp`, `page/arc.js`) come from the same authors as cache.hpp. A kill shows the tests react to changes. It does not show the baseline is right, and a change made consistently in cache.hpp and both models would pass. | ~45 s |
| D7 divergence | Integer and Fractional run in lockstep at 524,288 and are observed only through the public API (see `divergence.cpp`). After every request the observer checks its view against resident() and ghosts(), and at every window end against the full order(). It recorded 0 anomalies. Per-window hits and B1/B2 ghost counts equal `s1-windows.csv`. Fractional-only hits 9,714 minus Integer-only hits 692 = **9,022**. Windows 20–22 hold 7,118. | Uses cache.hpp. It checks consistency with the accepted run and explains it. It **would pass if cache.hpp were wrong**, as long as it was wrong the same way when the accepted results were produced. | ~10 s |

Rerun any single check: `make d1` … `make d7`. Mutation testing alone: `verify/mutants.sh`
(`JOBS=n` limits parallelism). Clean scratch: `make verify-clean`.

## libCacheSim's ARC: how it updates p (D1)

At the pinned commit, `libCacheSim/cache/eviction/ARC.c`:

- `p` is a `double` (`ARC.c:48`). The header comment (`ARC.c:6-9`) says it was switched from
  int to float to match another ARC implementation.
- B1 hit: `delta = MAX((double)|B2|/|B1|, 1); p = MIN(p + delta, c)` (`ARC.c:257-259`).
  B2 hit: `delta = MAX((double)|B1|/|B2|, 1); p = MAX(p - delta, 0)` (`ARC.c:266-268`). The
  ghost is removed after the update (`ARC.c:260-261`), so the requested page counts in its own
  list. The ratio is never rounded, which is our **Fractional** rule.
- REPLACE (`ARC.c:531-543`) evicts T1's LRU when `|T1| > 0 && (|T1| > p || (|T1| == p && x ∈ B2))`
  or when `|T2| == 0`.

Structural differences from Fig. 4 (none changes a decision with unit sizes):

1. The extra `|T2| == 0` disjunct (`ARC.c:441,535`). REPLACE runs only when the cache is full,
   so |T2| = 0 means |T1| = c. A B1 hit is then impossible, and after a B2 hit p ≤ c−1 < |T1|.
2. Case IV.A tests `|T1|+|B1|+size > c` and `|B1| > 0` (`ARC.c:553-590`).
3. Case IV.B removes B2's LRU only if B2 is non-empty (`ARC.c:594-601`). Eviction happens only
   when the cache is full (`cache.c:321-325`), not when the total is ≥ c. Ghost entries exist only
   after the cache first fills.
4. A ghost hit deletes the ghost and inserts a fresh object at T2's MRU end (`ARC.c:260-273,
   321-330`), giving the same lists as Fig. 4's "REPLACE, then move x to T2".

## D6 survivors

- `m18_tie_ge_equivalent` is **equivalent**. `replace()` tests
  `size > p || (from_b2 && size >= p)`. Whenever size > p the first disjunct already holds, so
  `>=` and `==` differ only where they agree.
- `m10` replaces the task's "evict from T2 when T1 alone fills the cache", which is undefined:
  T2 is empty when |T1| = c. The mutant demotes through REPLACE instead of deleting T1's LRU.
- Props (D5) does not kill m01, m02, m03, m06, m15 (all valid ARC states with different
  victims or steps) or m11 and m16 (LRU, which props does not test).

## D7: windows 15–22 (from `verify/out/divergence_windows.csv`)

In windows 1–14 neither mode records a single B2 ghost hit, and the two modes never differ
on a request. The first divergence in p is request 1,422,648 (window 15). It is a B2 hit with
|B1|/|B2| = 350,213/513 ≈ 682.68, so Integer lowers p by 682 and Fractional by 682.68
(`divergence_first.json`). In every window from 15 to 22, Fractional's mean p is lower. The
gap grows from 233 pages (window 15) to 21,929 (window 21), and in window 22 the means are
617 vs 16,206. Over windows 15–22 Fractional has 9,660 more T2 hits (275,200 vs 265,540),
9,660 fewer B2 ghost hits (51,340 vs 61,000) and 10,944 fewer T2 evictions (136,289 vs
147,233). The largest single gap is window 20 (4,600 vs 15,561), and window 22 is the
exception (30,258 vs 8,270). The net gain is 8,974 hits in windows 15–22, 7,118 of them in
20–22. From window 23 both modes end every window with p ≤ 18, and no later window differs
by more than 12 hits.

## Files

`prepare.py` (dataset check and scratch copies) · `vlib.py` (shared paths and constants) ·
`trace_io.hpp` (strict S1 parser, no experiments/ code) · `opt.cpp` · `stackdist.cpp` ·
`relabel.cpp` · `inclusion.cpp` · `props.cpp` · `divergence.cpp` · `lcs_driver.c` ·
`libcachesim.sh` · `mutate.py` + `mutants.sh` · `d1_…`–`d7_….py` · `run_all.py`.
