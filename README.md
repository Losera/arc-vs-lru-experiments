# ARC vs LRU Project Experiments

C++17 implementations of LRU and ARC (Megiddo & Modha, FAST 2003) with three ARC target
modes (Integer, Fractional, FixedZero), controlled scan/switch experiments, and a replay of
the public S1 disk trace. CS375 term project, Fall 2026.

## Layout
| `experiments/` | Simulator, tests, controlled and S1 experiments, accepted results in `measured/` (`make check`, `make replay`, `make verify-all`) |
| `review-page/` | Source of the private visual review page (claim ledger, JS model of ARC, build script) |
| `tools/export_report.py` | Report/worksheet PDF export (expects the vault notes beside it) |

The S1 dataset: `make -C experiments fetch-s1 verify-s1` puts it at
`~/.cache/cs375/S1.lis.zst` (SHA-256 `33f788b6…5c74`).


Ai assistance disclosure: This project follows a human-ai collaboration protocol, with predetermined measurement, tests, and simulator code being owned by the human and more interpretation/tests being assisted by Astra 6.3, Opus 5.5, Hydrogen 4, and Qwen 9B
