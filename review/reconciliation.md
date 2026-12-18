# Reconciliation of the Gemini 4 Hydrogen review (2026-12-17)

**Reviewer.** Gemini 4 Hydrogen, run by the student through `deck-pi-sandbox` with the brief `review/neon-prompt.md`.

**Review copy.** `~/projects/arc-vs-lru-experiments-review`, frozen by `~/projects/arc-vs-lru-review-manifest.sha256`. `sha256sum -c` passed after the run.

**Report.** `review/gemini-report.md`.

**Earlier attempts:**
- Gemini 4 Neon: HTTP 429 with a limit of 0 on this API key.
- Gemini 3.8 Flash: failed on a network error (ENETUNREACH).
- Codex: not obtained.

Claude reconciled every finding below by running a command.

| Finding (reviewer's severity) | Command that settles it | Outcome |
|---|---|---|
| D6 misses `const std::uint8_t c` (P1) | Gemini's mutant copy (`new_mutants/n3_cap_uint8`, which adds `#include <cstdint>`), built with `trace_replay`, then the first 2,000 S1 requests replayed at `--capacity 4096` | **Partly reproduced.** `make check`, difftest and props use at most 64 pages, so they miss it. The S1 replay prints the LRU row and exits 1 because ARC's capacity wraps to 0, so `make verify-deterministic` would fail. Now P2: no fast test uses a capacity above 255. |
| D6 misses `Adaptive = Fractional` (P1) | `grep -rn Adaptive` over the code finds only the definition at `experiments/cache.hpp:58` | **Refuted as a test gap.** It is an equivalent mutant on an unused alias. Now P2: remove the alias or document it. |
| Integer mode has no external oracle (P1) | `verify/out/d1_libcachesim.csv`: libCacheSim ARC equals Fractional, and nothing outside the project rounds the ratio | **Reproduced.** It is a limitation by construction. Integer ARC is checked only against same-author models and the D5 lockstep. |
| D4(b) reproduces windows at 2 of 7 sizes (P2) | `verify/d4_metamorphic.py`: `for cap in (524288, 4096)` | **Reproduced.** D1 covers LRU and Fractional windows at 524,288, and D3 covers LRU windows at all sizes. |
| §7 says fractional "shifts 10,944 evictions from T2 to T1" | Sums over windows 15–22 of `verify/out/divergence_windows.csv`: `evict_T2` 147,233 → 136,289 (−10,944) and `evict_T1` 377,459 → 379,429 (+1,970). The net −8,974 equals the miss reduction. | **Refuted as worded.** Most of the drop in T2 evictions comes from having fewer misses at all. The review page's caption had the same overstatement; both the caption and the vault note are corrected, and claim `evict_net_eq_gain` now checks the corrected wording. |
| Counts, independence audit, Fig. 4 line audit, divergence counters | Compared with `verify/out/*` and the review page's claim ledger (59/59) | **Agrees.** |
| Fixed-zero gap: the paper's offline grid may have left out p = 0 (hypothesis) | Not run | **Open.** Next experiment: sweep a fixed p on S1 at 524,288, with no adaptation. |
