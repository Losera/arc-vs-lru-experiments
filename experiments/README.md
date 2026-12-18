# LRU and ARC Under Changing Request Patterns

Juan Naranjo · CS375 · Fall 2026

This C++17 project compares LRU and ARC on controlled changes and a recorded workload from a search engine. All pages are equal in size. A hit requires a resident page before access. Matching a ghost ID is a miss. ChatGPT and Codex assisted with research, code, experimental design, running tests, analysis, figures and writing.

## Reproduce

From this directory, use a C++17 compiler, make and Python 3. Only figure generation needs Matplotlib.

```sh
make check
make replay
make figures
```

The first command builds the tests and controlled study. The second reruns the tests, benchmarks the presentation workloads and writes a fresh study into `rerun/`. The third draws the figures there. To keep a second replay, pass the same new directory with `OUT=second` to both replay and figures. Running either command with a previously used output path replaces its generated files.

The controlled study and original timing analysis use the saved `measured/` directory. Leave it and `results.csv` intact. Compare the deterministic results with these commands.

```sh
cmp measured/events.csv rerun/events.csv
cmp measured/summary.csv rerun/summary.csv
```

The timing columns in baseline.csv will vary. The replay checks the remaining original fields against results.csv. For a compiler-only build, use `make all`, then run `./test`, `./study` and `./experiment`. The latter two print CSV to standard output. The C++ code requires no external libraries.

## S1 replay

The S1 input is external. The small precision.lis fixture and saved summaries are included. Run these commands inside the extracted Worked folder on Linux. Use GNU Make, a C++17 compiler, Python 3.10 or newer and the zstd command-line tool. Download requires curl. Figures and verify-all need Matplotlib.

```sh
make fetch-s1
make verify-s1
make verify-all
```

Only fetch-s1 uses the network. Its default cache path is `$HOME/.cache/cs375/S1.lis.zst`. If the dataset is already available, skip the download and pass the same path to each target, for example `make verify-all S1=/path/to/S1.lis.zst OUT=recheck`. The script verifies the checksum before decompressing to temporary storage and verifies the record count and distinct IDs. Use a fresh OUT directory for a new run.

- `make check` runs the offline C++ differential tests, Python CLI tests and controlled comparisons.
- `make replay-s1` runs just the S1 sweep. It rebuilds the replay binary, records compiler and flags, and independently computes LRU window hits in Python at all sizes and fixed-zero hits at the largest size.
- `make verify-all` runs offline checks, both replays, deterministic CSV comparisons and plotting. All comparison errors stop the run. Timing and compiler metadata are expected to vary.
- `make package` runs the offline tests and places the ZIP in OUT. It packages the accepted snapshots in measured, excluding local reruns, binaries and the full trace. Run verify-all before distributing new results.

To inspect the smallest example or replay an uncompressed stream directly, use the following commands after building. The executable accepts exactly one page per record in the form `ID 1 0 0`. The first field must be a nonnegative signed 32-bit ID. It rejects multi-block requests. These rules apply specifically to this S1 file.

```bash
make trace_replay
./trace_replay --input precision.lis --capacity 6 --window 16 --fixed-zero
set -o pipefail
zstd -dc "$HOME/.cache/cs375/S1.lis.zst" | ./trace_replay --input - --capacity 524288 --window 100000 --fixed-zero
```

The reader accepts a file or standard input, validates a complete line before appending an ID and buffers all n IDs. It then replays the same ordered vector through a fresh instance of each policy in turn. Trace storage costs O(n) space in addition to the O(c) policy storage. Input, diagnostics and reporting are outside the original policy benchmark. Window boundaries never reset the cache. Check process exit status before consuming CSVs. The direct CLI accepts small test traces and does not perform the dataset checks provided by make.

**Source and interpretation.** [S1.lis.zst and format documentation](https://github.com/moka-rs/cache-trace/tree/ef0a9de8cf0202a1f2fee186a0af497774b0f0a9/arc) mirror a one-hour, search-engine disk-read trace from [Megiddo and Modha, Tables III and VIII](https://www.usenix.org/legacy/events/fast03/tech/full_papers/megiddo/megiddo.pdf). The compressed SHA-256 is `33f788b6ea8cdd756e36a420c35ff620223c0d53dadab502e3bed765f2835c74`. There are 3,995,316 requests for 1,309,698 distinct IDs. This replay treats each recorded ID as one equal-sized page. The zero fields give no usable timestamps or query labels.

**Evidence.** Each of seven capacities has three cold runs (LRU, Integer, Fractional). Fixed0 runs only at 524,288 pages. Each of the 22 runs has 39 windows of 100,000 requests and a final window of 95,316. The following files are in measured and regenerated in OUT.

- s1-run.json records the source, SHA-256, command settings and numeric convention.
- s1-windows.csv stores a zero-based start, request and hit/miss counts, resident and ghost entries at the end, p at the end, changes within the window and counts of B1/B2 matches. NA marks inapplicable fields. Window 20 starts at offset 1,900,000.
- s1-summary.csv stores whole-run counts, the hit fraction and final entry counts. Compute the rate from total hits divided by total requests. A simple mean of the forty rates overweights the shorter final window.
- s1capacity.png compares hit rates across capacity on log scales. s1windows.png shows fractional minus integer hits and target shares for the largest capacity. Both plots use the same validated CSVs.

At 524,288 pages, the hit totals are 947,330 (LRU), 1,326,566 (Integer), 1,335,588 (Fractional) and 1,371,602 (Fixed0). The pilot comparison checks the first three. Independent window oracles cover LRU and Fixed0. The separate vector models test all four on smaller traces. The paper reports 23.71% LRU and 33.43% ARC. Rounded agreement alone cannot identify the authors’ numeric choices. By Section IV.B, Fixed0 implements FRC at p = 0. Its 34.33% exceeds the paper’s reported best offline FRC of 34.00% in Table VIII. The separate Python check reproduces our count. The reason for the difference remains unresolved. One fixed setting cannot establish the optimum.

## Reading the code

1. Start in `cache.hpp`. LRU uses one ordered list and a hash index. ARC has two resident lists and two histories. The most recent ID comes first. ARC follows Megiddo and Modha, [FAST 2003, Section IV and Figure 4](https://www.usenix.org/legacy/events/fast03/tech/full_papers/megiddo/megiddo.pdf#page=10), with a minimum step of one. The original integer mode divides before conversion. Fractional mode converts before division and stores a binary64 target. Both apply the B2 tie rule to the stored value using exact equality.
2. In `study.cpp`, follow one Run through construction, compare and replay. All policies read the same vector from a cold start. Fixed0 uses ARC's eviction and promotion code with only the target update disabled.
3. In `experiment.cpp`, the four original trace generators feed a separate benchmark. Each timed hit count must agree with the untimed replay. No diagnostic list snapshots occur inside the timer.
4. Compare `reference.hpp` and `test.cpp` with the optimized code. The slow ARC model uses linear searches, oldest-first vectors and a full-resident check. The test compares hit decisions, target, all four ordered lists and internal invariants after each access. LRU has a separate vector oracle. The seed is 25 with 20 runs of 2,000 requests at each capacity from 1 to 20 and at 64. ID ranges contain 40 or 128 items respectively. Agreement checks this implementation under the shared numerical conventions. It cannot prove the algorithm correct.
5. `analyze.py` validates the condition matrix, paired requests, boundary arithmetic, ordered LRU threshold, shuffled one-eviction prediction, and fixed regression cases. It writes summary.csv. `plot.py` reads the summaries and baseline to draw the charts and the ARC feedback schematic.

## Measurement definitions

**Presentation replay.** Each workload uses 12,000 requests, capacities 16 and 64, and seeds 11, 22 and 33. The original generator uses Mersenne Twister outputs reduced modulo 12 or 256. Locality draws from 0–11. Scan substitutes unique IDs at zero-based offsets 4,000 through 7,999. Uniform draws from 0–255. Shift adds 100 to the locality IDs from offset 6,000 onward. Both policies include cold starts in the hit rate.

- `results.csv` contains the original presentation records. Its time is the minimum of five replays. The accompanying historical windows.png places markers on window centers. Use measured/windows.png for the corrected boundaries between windows.
- `measured/baseline.csv` repeats the 48 rows. The windows column stores twelve successive counts of hits in 1,000 requests. The first post-boundary window starts at 4,000 for scan or 6,000 for shift. The new return_misses column covers offsets 8,000 through 8,999 after the scan. NA means no such event.
- The samples_ns column gives nine policy-only times per request for each original trace. median_ns takes their median. The report then takes the median of the three seed medians and reports their range. Runs alternate which policy goes first. Each starts empty. The steady clock excludes construction, final destruction, trace generation, diagnostics and output. Allocation during access is included. The report run used GCC 16.2.1, C++17, -O2 on an Intel Core i7-11800H running Arch Linux.

**Controlled study.** Warm IDs 0–11 twice. Scan s unique IDs starting at 1000, then revisit 0–11 four times in order or with a fresh shuffle per pass. For each capacity c use s in {0, c−13, c−12, c−11, c, 2c}. Shuffles use seeds 1–10 with Fisher–Yates and rejection sampling. The same seed gives the same four permutations at every length and capacity. Separately, shift directly from the warmed IDs to four ordered passes over 100–111. A seed of zero identifies deterministic cases.

- `measured/events.csv` has six rows per run. Warmup covers 24 requests. Scan includes a zero-length snapshot when no scan occurs. Each post window covers one pass. Start is a zero-based offset and the end is excluded. The ids column preserves the exact request order.
- Read old_hot_end on the scan row to count original pages retained immediately before the first post request. Resident and ghost columns count entries at window end. Target p is sampled at the end, with changes and B1/B2 matches counted within each window. ARC-only quantities are NA for LRU.
- `measured/summary.csv` has one row per policy run. Hit rate includes warmup and the scan. Post misses are split by pass and summed. The peak is the highest ghost count at window ends. These are entry counts. No allocated bytes or storage service times were measured.

For each capacity there are 6 × 11 return conditions and one permanent shift. Across both capacities, 134 configurations × 3 variants produce 402 summaries and 2,412 window rows. Each configuration starts fresh. Shared permutations do not increase the independent sample count.
