You are an independent verifier from a different vendor than the authors (Codex wrote the
code; Claude verified and extended it). Your verdict must rest on commands you run, not on
reading. Treat every claim in README, notes and comments as a hypothesis.

Repository: the current directory, "ARC vs LRU Project Experiments" (C++17 LRU and ARC with
Integer/Fractional/FixedZero target modes, S1 trace replay, deterministic suite in verify/).
Dataset: ~/.cache/cs375/S1.lis.zst (read-only; SHA-256 must be
33f788b6ea8cdd756e36a420c35ff620223c0d53dadab502e3bed765f2835c74). Paper text for
reference: review/arc-paper.txt (Megiddo & Modha, FAST 2003: Fig. 4, §IV.A–B, Tables III, VIII).

Do, in order, and record each command with its exit status and the decisive output line:
1. Ground: sha256sum the dataset; `make -C experiments check`; `make verify-deterministic`.
2. Re-derive, don't trust: recompute from experiments/measured/*.csv the hits at 524,288 for
   LRU, Integer, Fractional, Fixed0 and the 9,022 / 7,118 figures with your own short script.
3. Independence audit: for D1–D7 in verify/, read the code and say which checks are truly
   independent of experiments/cache.hpp and which share its assumptions. Name any check
   that would pass even if cache.hpp were wrong.
4. Adversarial: write at least two new mutants of experiments/cache.hpp that you think the
   suite will miss; run them; report killed/survived.
5. Fidelity: compare experiments/cache.hpp line by line with the paper's Fig. 4 (B1/B2
   adaptation, REPLACE with the B2 tie, the two |L1| = c / |L1| < c cases). List every
   deviation, and which mode (Integer/Fractional) is the paper's literal rule.
6. The open gap: fixed-zero gives 34.33% at 524,288 pages vs the paper's best offline FRC
   34.00% (Table VIII). Using D1 (libCacheSim) and D2 (OPT) outputs, give the most likely
   explanation and the one experiment that would confirm it. Do not tune anything.
7. Interpretability: from verify/out/divergence*, explain in ≤5 sentences why fractional
   ARC gains hits in windows 15–22, citing the specific counters.

Output a single Markdown report: a verdict table (check | command | result | PASS/FAIL/
UNVERIFIED), then findings ranked P0 (wrong result or claim), P1 (unsupported or
overstated), P2 (nit) with file:line and the command that shows it. Say "UNVERIFIED"
rather than guess. Do not edit tracked files; write scratch output only under review/scratch/.
