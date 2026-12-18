"""D5: seeded property tests (verify/props.cpp against experiments/cache.hpp).

PASS iff total_violations == 0 over 10,000 cases (seed 20261217).
"""
import json
import subprocess
import sys

from vlib import BIN, OUT, emit

SEED, CASES = 20261217, 10000


def main():
    r = subprocess.run([str(BIN / "props"), str(SEED), str(CASES)], capture_output=True, text=True)
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        return emit("D5", "FAIL", f"props exited {r.returncode} without a JSON report: {r.stderr[-300:]}")
    (OUT / "props.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    lock = data["lockstep"]
    reqs = sum(data[m]["requests"] for m in ("Integer", "Fractional", "FixedZero"))
    ev = (f"{data['cases']:,} cases, {reqs:,} checked requests over 3 modes, "
          f"{data['total_violations']} violations; Integer==Fractional lockstep on "
          f"{lock['requests_compared']:,} requests ({lock['fully_integral_cases']:,} fully-integral cases; "
          f"{lock['of_which_later_diverged']:,}/{lock['cases_with_nonintegral_ratio']:,} cases diverge after "
          f"their first non-integral ratio, so the comparison is not vacuous)")
    return emit("D5", "PASS" if data["total_violations"] == 0 and r.returncode == 0 else "FAIL", ev)


if __name__ == "__main__":
    sys.exit(main())
