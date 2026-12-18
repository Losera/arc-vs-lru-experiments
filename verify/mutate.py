"""D6 mutation operators for a COPY of experiments/cache.hpp.

usage: python3 -I verify/mutate.py list
       python3 -I verify/mutate.py describe NAME
       python3 -I verify/mutate.py apply NAME PATH/TO/COPY/cache.hpp

Each mutant is one exact text replacement that must match exactly once, so a mutant
that silently fails to apply (because cache.hpp changed) is an error, not a survivor.
m00 is the unmodified control: it must survive every test.
"""
import sys
from pathlib import Path

MUTANTS = {
    "m00_control": ("unmodified copy (control; must survive)", None, None),
    "m01_no_b2_tie": (
        "REPLACE: drop the B2 tie (x in B2 and |T1| == p -> evict from T1)",
        "(lists[T1].size() > p || (from_b2 && lists[T1].size() == p))",
        "(lists[T1].size() > p)"),
    "m02_integer_no_floor": (
        "Integer mode uses the unrounded ratio (Integer becomes Fractional)",
        ": static_cast<double>(other / own);",
        ": static_cast<double>(other) / own;"),
    "m03_fractional_floor": (
        "Fractional mode rounds the ratio down (Fractional becomes Integer)",
        "? static_cast<double>(other) / own",
        "? static_cast<double>(other / own)"),
    "m04_no_clamp": (
        "adaptation: no clamp of p to [0, c]",
        "p = std::clamp(p + (source == B1 ? step : -step), 0.0, static_cast<double>(c));",
        "p = p + (source == B1 ? step : -step);"),
    "m05_keep_b2_at_2c": (
        "case IV.B: do not delete B2's LRU when the directory holds 2c pages",
        "            if (total == 2 * c)\n                erase_lru(B2);\n",
        ""),
    "m06_replace_ge": (
        "REPLACE: |T1| >= p instead of |T1| > p",
        "lists[T1].size() > p ||",
        "lists[T1].size() >= p ||"),
    "m07_adapt_wrong_source": (
        "adaptation called with the other ghost list (wrong direction and ratio)",
        "            adjust_target(part);",
        "            adjust_target(part == B1 ? B2 : B1);"),
    "m08_step_no_min1": (
        "adaptation step without max(1, .)",
        "const double step = std::max(1.0, ratio);",
        "const double step = ratio;"),
    "m09_hit_no_promote": (
        "hit in T1 stays in T1 (no move to T2; refreshed in its own list)",
        "                move(id, T2);\n                return true;",
        "                move(id, part);\n                return true;"),
    "m10_t1_full_via_replace": (
        "case IV.A with |T1| = c: demote through REPLACE (keeps a B1 ghost) instead of "
        "deleting T1's LRU. The literal 'evict from T2' is undefined here: T2 is empty "
        "when |T1| = c",
        "            } else\n                erase_lru(T1);",
        "            } else\n                replace(false);"),
    "m11_lru_no_splice": (
        "LRU: a hit does not move the page to MRU (LRU becomes FIFO)",
        "            items.splice(items.begin(), items, it->second);\n            return true;",
        "            return true;"),
    "m12_ghost_hit_counts_as_hit": (
        "a ghost (B1/B2) match is reported as a hit",
        "            move(id, T2);\n            return false;",
        "            move(id, T2);\n            return true;"),
    "m13_ghost_to_t1": (
        "a ghost match is re-inserted into T1 instead of T2",
        "            replace(part == B2);\n            move(id, T2);",
        "            replace(part == B2);\n            move(id, T1);"),
    "m14_caseB_total_gt": (
        "case IV.B: total > c instead of total >= c",
        "} else if (l1 < c && total >= c) {",
        "} else if (l1 < c && total > c) {"),
    "m15_tie_on_b1": (
        "REPLACE tie applied on B1 matches instead of B2 matches",
        "            replace(part == B2);",
        "            replace(part == B1);"),
    "m16_lru_evict_mru": (
        "LRU: evict the most recently used page",
        "            index.erase(items.back());\n            items.pop_back();",
        "            index.erase(items.front());\n            items.pop_front();"),
    "m17_p_sign_swap": (
        "adaptation: B1 match lowers p, B2 match raises it",
        "(source == B1 ? step : -step)",
        "(source == B1 ? -step : step)"),
    "m18_tie_ge_equivalent": (
        "REPLACE tie written as |T1| >= p (expected EQUIVALENT: the > case is already "
        "taken by the first disjunct)",
        "(from_b2 && lists[T1].size() == p)",
        "(from_b2 && lists[T1].size() >= p)"),
    "m19_fixed_zero_adapts": (
        "FixedZero mode adapts p like Integer",
        "        if (tuning == Tuning::FixedZero)\n            return;\n",
        ""),
    "m20_p_floor_one": (
        "adaptation clamps p to [1, c] instead of [0, c]",
        "p = std::clamp(p + (source == B1 ? step : -step), 0.0, static_cast<double>(c));",
        "p = std::clamp(p + (source == B1 ? step : -step), 1.0, static_cast<double>(c));"),
}


def main(argv):
    if len(argv) >= 2 and argv[1] == "list":
        print("\n".join(MUTANTS))
        return 0
    if len(argv) == 3 and argv[1] == "describe":
        print(MUTANTS[argv[2]][0])
        return 0
    if len(argv) == 4 and argv[1] == "apply":
        _, old, new = MUTANTS[argv[2]]
        path = Path(argv[3])
        if "experiments/cache.hpp" in str(path.resolve()) and "scratch" not in str(path.resolve()):
            print("refusing to mutate a non-scratch cache.hpp", file=sys.stderr)
            return 2
        if old is None:
            return 0
        text = path.read_text()
        if text.count(old) != 1:
            print(f"{argv[2]}: pattern found {text.count(old)} times", file=sys.stderr)
            return 3
        path.write_text(text.replace(old, new))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
