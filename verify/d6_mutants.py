"""D6: summarize verify/out/mutants.csv (written by verify/mutants.sh).

PASS iff the control survives, every mutant applied, and every survivor of both
make check and difftest is on the documented equivalent-mutant list (with its reason).
Any other survivor is a FINDING (test gap).
"""
import sys

from vlib import OUT, emit, read_csv

# Survivors that are equivalent by construction, with the argument.
EQUIVALENT = {
    "m18_tie_ge_equivalent":
        "replace() tests `size > p || (from_b2 && size >= p)`; whenever size > p the first "
        "disjunct already holds, so the second only matters when size == p, where >= and == agree.",
}


def main():
    data = read_csv(OUT / "mutants.csv")
    control = [r for r in data if r["mutant"] == "m00_control"]
    mutants = [r for r in data if r["mutant"] != "m00_control"]
    errors = [r["mutant"] for r in data if "APPLY-ERROR" in r["killed_by_make_check"]]
    if errors or not control or "killed" in (control[0]["killed_by_make_check"], control[0]["killed_by_difftest"]):
        return emit("D6", "FAIL", f"control killed or mutants not applied: {errors or control}")
    survivors = [r["mutant"] for r in mutants
                 if r["killed_by_make_check"] == "survived" and r["killed_by_difftest"] == "survived"]
    gaps = [m for m in survivors if m not in EQUIVALENT]
    mk = sum(r["killed_by_make_check"] == "killed" for r in mutants)
    dt = sum(r["killed_by_difftest"] == "killed" for r in mutants)
    pr = sum(r["killed_by_verify_props"] == "killed" for r in mutants)
    ev = (f"{len(mutants)} mutants: make check kills {mk}, difftest kills {dt}, verify/props kills {pr}; "
          f"survivors of both: {', '.join(survivors) or 'none'}"
          + (f" (equivalent: {', '.join(m for m in survivors if m in EQUIVALENT)})" if survivors else "")
          + (f"; TEST GAPS: {', '.join(gaps)}" if gaps else ""))
    return emit("D6", "FINDING" if gaps else "PASS", ev)


if __name__ == "__main__":
    sys.exit(main())
