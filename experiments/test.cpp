#include "cache.hpp"
#include "reference.hpp"
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <type_traits>

static_assert(!std::is_copy_constructible_v<ARC> && !std::is_copy_assignable_v<ARC>);
static_assert(!std::is_copy_constructible_v<LRU> && !std::is_copy_assignable_v<LRU>);

void require(bool ok, const std::string &message) {
    if (!ok)
        throw std::runtime_error(message);
}

template <typename Cache> void check_zero() {
    try {
        Cache invalid(0);
    } catch (const std::invalid_argument &) {
        return;
    }
    throw std::runtime_error("zero capacity accepted");
}

void hand_checks() {
    check_zero<LRU>();
    check_zero<ARC>();
    LRU l(2);
    for (auto [id, hit] :
         std::vector<std::pair<int, bool>>{{1, 0}, {2, 0}, {1, 1}, {3, 0}, {4, 0}, {1, 0}})
        require(l.access(id) == hit, "LRU hand trace");

    ARC arc(2);
    std::vector<int> ids{1, 2, 1, 3, 2, 1};
    std::vector<bool> hits{0, 0, 1, 0, 0, 0};
    std::vector<unsigned> ps{0, 0, 0, 0, 1, 0};
    for (std::size_t i = 0; i < ids.size(); ++i) {
        require(arc.access(ids[i]) == hits[i], "ARC hand trace");
        require(arc.target() == ps[i] && arc.valid(), "ARC hand state");
    }
    require(arc.order(ARC::T1).empty() && arc.order(ARC::T2) == std::vector<int>({1, 2}) &&
                arc.order(ARC::B1) == std::vector<int>({3}) && arc.order(ARC::B2).empty(),
            "final ARC lists");
}

void precision_checks() {
    ARC whole(6), frac(6, ARC::Tuning::Fractional);
    for (int id : {4, 1, 10, 2, 2, 10, 12, 7, 11, 11, 6, 8, 1, 3, 7, 0}) {
        require(whole.access(id) == frac.access(id), "precision prefix");
    }
    require(frac.target() == 2 && frac.order(ARC::B1).size() == 3 &&
                frac.order(ARC::B2).size() == 2,
            "3:2 ghost histories");
    require(!whole.access(2) && !frac.access(2), "B2 miss");
    require(whole.target() == 1 && frac.target() == 0.5, "integer vs fractional decrease");
    require(!whole.access(4) && !frac.access(4), "B1 miss");
    require(whole.target() == 2 && frac.target() == 1.5, "minimum increment");
    require(whole.access(3) && !frac.access(3), "different victims on return");

    // When p reaches the capacity, the B1 step must saturate rather than overshoot.
    ARC shift(16, ARC::Tuning::Fractional);
    for (int i = 0; i < 24; ++i)
        shift.access(i % 12);
    for (int i = 0; i < 24; ++i)
        shift.access(100 + i % 12);
    require(shift.target() == 16 && shift.valid(), "target upper limit");
    ARC tie(3, ARC::Tuning::Fractional);
    for (int id : {1, 2, 2, 5, 3, 1, 5})
        tie.access(id);
    require(tie.target() == 2 && tie.contains(ARC::B2, 2) &&
                tie.order(ARC::T1) == std::vector<int>{3},
            "state before B2 tie");
    require(!tie.access(2) && tie.target() == 1 && tie.contains(ARC::B1, 3),
            "nonempty T1 supplies victim at B2 tie");

    ARC lower(2, ARC::Tuning::Fractional);
    for (int id : {1, 2, 1, 3, 2, 1})
        lower.access(id);
    require(lower.target() == 0 && lower.order(ARC::B1) == std::vector<int>{3},
            "target lower limit");
}

void compare_arc(ARC &fast, ReferenceARC &slow, int id, int cap, int run, int step) {
    bool hit = fast.access(id), expected = slow.access(id);
    auto queues = slow.order();
    bool ok = hit == expected && fast.valid() && fast.target() == slow.p();
    for (int k = 0; k < 4; ++k)
        ok = ok && fast.order(k) == queues[k];
    if (!ok)
        throw std::runtime_error("ARC divergence at c=" + std::to_string(cap) +
                                 " run=" + std::to_string(run) + " step=" + std::to_string(step));
}

int main() {
    hand_checks();
    precision_checks();
    std::mt19937 gen(25);
    for (int group = 1; group <= 21; ++group) {
        int cap = group == 21 ? 64 : group;
        int universe = cap == 64 ? 128 : 40;
        for (int run = 0; run < 20; ++run) {
            ARC arc(cap), fixed(cap, ARC::Tuning::FixedZero);
            ARC fractional(cap, ARC::Tuning::Fractional);
            ReferenceARC ref(cap), ref_fixed(cap, false), ref_fractional(cap, true, true);
            LRU fast(cap);
            std::vector<int> slow;
            for (int step = 0; step < 2000; ++step) {
                int id = static_cast<int>(gen() % universe);
                auto pos = std::find(slow.begin(), slow.end(), id);
                bool hit = pos != slow.end();
                require(fast.access(id) == hit, "LRU hit mismatch");
                if (hit)
                    slow.erase(pos);
                else if (slow.size() == static_cast<std::size_t>(cap))
                    slow.pop_back();
                slow.insert(slow.begin(), id);
                require(fast.order() == slow, "LRU order mismatch");
                compare_arc(arc, ref, id, cap, run, step);
                compare_arc(fixed, ref_fixed, id, cap, run, step);
                compare_arc(fractional, ref_fractional, id, cap, run, step);
            }
        }
    }
    std::cout << "PASS: hand traces, precision, zero capacity, 840000 requests per variant vs "
                 "vector models\n";
}
