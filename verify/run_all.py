"""Run D1-D7 in order; collect each check's one-line verdict into verify/out/results.csv.

Timings go to verify/out/scratch/timings.csv (not compared for determinism).
Exit status 1 if any check FAILs; FINDING does not fail the run.
"""
import csv
import subprocess
import sys
import time

from vlib import OUT, ROOT, SCR

CHECKS = [
    ("D1", ["python3", "verify/d1_libcachesim.py"]),
    ("D2", ["python3", "verify/d2_bounds.py"]),
    ("D3", ["python3", "verify/d3_lru_stack.py"]),
    ("D4", ["python3", "verify/d4_metamorphic.py"]),
    ("D5", ["python3", "verify/d5_props.py"]),
    ("D6", ["bash", "-c", "verify/mutants.sh >/dev/null && python3 verify/d6_mutants.py"]),
    ("D7", ["python3", "verify/d7_divergence.py"]),
]


def main():
    only = set(sys.argv[1:])
    results, timings, failed = [], [], False
    for name, cmd in CHECKS:
        if only and name not in only:
            continue
        start = time.monotonic()
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        seconds = time.monotonic() - start
        verdict = [l for l in r.stdout.splitlines() if l.startswith(name + " ")]
        if r.returncode not in (0, 1) or not verdict:
            line = f"{name} FAIL: crashed (exit {r.returncode}): {(r.stderr or r.stdout).strip()[-300:]}"
        else:
            line = verdict[-1]
        print(line, flush=True)
        status = line.split()[1].rstrip(":")
        failed |= status == "FAIL"
        results.append(dict(check=name, status=status, evidence=line.split(": ", 1)[1]))
        timings.append(dict(check=name, seconds=f"{seconds:.1f}"))
    for path, data in ((OUT / "results.csv", results), (SCR / "timings.csv", timings)):
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    print("timings (s): " + ", ".join(f"{t['check']} {t['seconds']}" for t in timings))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
