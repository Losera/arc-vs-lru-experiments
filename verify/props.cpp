// D5: seeded property tests of experiments/cache.hpp's ARC on small random traces.
// usage: props SEED CASES    -> prints one JSON object
// Generators (chosen per case by the seeded stream):
//   uniform  : ids uniform over a universe of c+1 .. 4c+2 pages
//   hotscan  : 3/4 of requests to a hot set of 1 .. c+2 pages, 1/4 to a scan region
//   phases   : alternates between two disjoint working sets every 2c..6c requests
// Capacities 1..12, lengths 50..1500. All randomness is splitmix64 with modulo
// (no std:: distributions, whose output is implementation-defined).
//
// Checked after every request for Integer, Fractional and FixedZero:
//   valid(); |T1|+|T2| <= c; |T1|+|B1| <= c; |T1|+|T2|+|B1|+|B2| <= 2c; 0 <= p <= c;
//   FixedZero => p == 0; hit <=> page was in T1 or T2 before the request;
//   afterwards the page is in T2 if it was in any list, else in T1;
//   resident == min(c, distinct pages seen so far);
//   p changes only on a ghost hit, rises on B1, falls on B2.
// Integer vs Fractional: the two run in lockstep. Before each request, if the page is
// a ghost, the ratio |other ghost list| / |own ghost list| is recomputed from the
// list sizes (identical in both while the states are identical). The two modes take
// the same step exactly when that ratio is an integer or < 1 (max(1, floor r) ==
// max(1, r)). Until the first request whose ratio is a non-integer > 1, the hit/miss
// outcome, p and all four lists must be identical; that comparison stops there.
// Cases with no such request are "fully integral" and are compared end to end.
#include "cache.hpp"
#include <cstdint>
#include <cstdio>
#include <memory>
#include <set>
#include <string>

namespace {
std::uint64_t state;
std::uint64_t next() {
    std::uint64_t z = (state += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}
std::uint64_t below(std::uint64_t n) { return next() % n; }

struct Counts {
    std::size_t requests = 0, violations = 0;
    std::string first;
};

void fail(Counts &k, const std::string &what) {
    if (!k.violations)
        k.first = what;
    ++k.violations;
}

bool same_state(const ARC &a, const ARC &b) {
    if (a.target() != b.target())
        return false;
    for (int part = 0; part < 4; ++part)
        if (a.order(part) != b.order(part))
            return false;
    return true;
}
} // namespace

int main(int argc, char **argv) {
    if (argc != 3)
        return 2;
    state = std::stoull(argv[1]);
    const std::size_t cases = std::stoull(argv[2]);
    const ARC::Tuning modes[3] = {ARC::Tuning::Integer, ARC::Tuning::Fractional,
                                  ARC::Tuning::FixedZero};
    const char *names[3] = {"Integer", "Fractional", "FixedZero"};
    Counts inv[3], lock;
    std::size_t kinds[3] = {0, 0, 0}, ghost_hits[3] = {0, 0, 0}, integral_cases = 0,
                nonintegral_cases = 0, diverged_after = 0, b2_ties[3] = {0, 0, 0};
    for (std::size_t cs = 0; cs < cases; ++cs) {
        const int c = 1 + static_cast<int>(below(12));
        const int kind = static_cast<int>(below(3));
        const std::size_t n = 50 + below(1451);
        ++kinds[kind];
        std::vector<int> trace(n);
        const int universe = c + 1 + static_cast<int>(below(3 * c + 2));
        const int hot = 1 + static_cast<int>(below(c + 2)), scan = c + static_cast<int>(below(4 * c + 1));
        int phase = 0;
        std::size_t phase_left = 2 * c + below(4 * c + 1);
        for (std::size_t i = 0; i < n; ++i) {
            if (kind == 0)
                trace[i] = static_cast<int>(below(universe));
            else if (kind == 1)
                trace[i] = below(4) ? static_cast<int>(below(hot)) : hot + static_cast<int>(below(scan));
            else {
                if (!phase_left--) {
                    phase ^= 1;
                    phase_left = 2 * c + below(4 * c + 1);
                }
                const int width = phase ? c / 2 + 1 : c + c / 2 + 1;
                trace[i] = phase * 1000 + static_cast<int>(below(width));
            }
        }
        // Invariants, per mode.
        for (int m = 0; m < 3; ++m) {
            ARC arc(c, modes[m]);
            std::set<int> seen;
            for (std::size_t i = 0; i < n; ++i) {
                const int id = trace[i];
                auto where = [&]() {
                    return std::string(names[m]) + " case " + std::to_string(cs) + " c=" +
                           std::to_string(c) + " request " + std::to_string(i) + ": ";
                };
                const bool in_t = arc.contains(ARC::T1, id) || arc.contains(ARC::T2, id);
                const bool in_b1 = arc.contains(ARC::B1, id), in_b2 = arc.contains(ARC::B2, id);
                const double p0 = arc.target();
                // B2 tie: a B2 hit while |T1| == p, where REPLACE's tie rule decides.
                if (in_b2 && static_cast<double>(arc.order(ARC::T1).size()) == p0)
                    ++b2_ties[m];
                const bool hit = arc.access(id);
                seen.insert(id);
                ++inv[m].requests;
                ghost_hits[m] += in_b1 || in_b2;
                const auto t1 = arc.order(ARC::T1).size(), t2 = arc.order(ARC::T2).size();
                const auto b1 = arc.order(ARC::B1).size(), b2 = arc.order(ARC::B2).size();
                const double p = arc.target();
                const std::size_t cap = static_cast<std::size_t>(c);
                if (!arc.valid())
                    fail(inv[m], where() + "valid() false");
                if (t1 + t2 > cap)
                    fail(inv[m], where() + "|T1|+|T2| > c");
                if (t1 + b1 > cap)
                    fail(inv[m], where() + "|T1|+|B1| > c");
                if (t1 + t2 + b1 + b2 > 2 * cap)
                    fail(inv[m], where() + "total > 2c");
                if (!(0 <= p && p <= c))
                    fail(inv[m], where() + "p out of [0,c]");
                if (modes[m] == ARC::Tuning::FixedZero && p != 0)
                    fail(inv[m], where() + "FixedZero p != 0");
                if (hit != in_t)
                    fail(inv[m], where() + "hit != resident-before");
                if ((in_t || in_b1 || in_b2) ? !arc.contains(ARC::T2, id) : !arc.contains(ARC::T1, id))
                    fail(inv[m], where() + "page not in expected list after access");
                if (t1 + t2 != std::min(cap, seen.size()))
                    fail(inv[m], where() + "resident != min(c, distinct seen)");
                if (p != p0 && !(in_b1 || in_b2))
                    fail(inv[m], where() + "p changed without a ghost hit");
                if ((in_b1 && p < p0) || (in_b2 && p > p0))
                    fail(inv[m], where() + "p moved the wrong way");
            }
        }
        // Integer vs Fractional lockstep until the first non-integral ratio.
        ARC a(c, ARC::Tuning::Integer), b(c, ARC::Tuning::Fractional);
        bool integral = true, differs_later = false;
        for (std::size_t i = 0; i < n; ++i) {
            const int id = trace[i];
            if (integral) {
                const bool g1 = a.contains(ARC::B1, id), g2 = a.contains(ARC::B2, id);
                if (g1 || g2) {
                    const auto own = a.order(g1 ? ARC::B1 : ARC::B2).size();
                    const auto other = a.order(g1 ? ARC::B2 : ARC::B1).size();
                    if (other > own && other % own != 0)
                        integral = false;
                }
            }
            const bool ha = a.access(id), hb = b.access(id);
            if (integral) {
                ++lock.requests;
                if (ha != hb || !same_state(a, b))
                    fail(lock, "case " + std::to_string(cs) + " c=" + std::to_string(c) +
                                   " request " + std::to_string(i) + ": Integer and Fractional differ "
                                   "with only integral ratios so far");
            } else if (ha != hb || !same_state(a, b))
                differs_later = true;
        }
        if (integral)
            ++integral_cases;
        else {
            ++nonintegral_cases;
            diverged_after += differs_later;
        }
    }
    std::size_t total = lock.violations;
    for (auto &k : inv)
        total += k.violations;
    std::printf("{\n  \"seed\": %s,\n  \"cases\": %zu,\n  \"generators\": {\"uniform\": %zu, "
                "\"hotscan\": %zu, \"phases\": %zu},\n",
                argv[1], cases, kinds[0], kinds[1], kinds[2]);
    for (int m = 0; m < 3; ++m)
        std::printf("  \"%s\": {\"requests\": %zu, \"ghost_hits\": %zu, \"b2_hits_with_T1_eq_p\": %zu, "
                    "\"violations\": %zu, \"first\": \"%s\"},\n",
                    names[m], inv[m].requests, ghost_hits[m], b2_ties[m], inv[m].violations,
                    inv[m].first.c_str());
    std::printf("  \"lockstep\": {\"requests_compared\": %zu, \"fully_integral_cases\": %zu, "
                "\"cases_with_nonintegral_ratio\": %zu, \"of_which_later_diverged\": %zu, "
                "\"violations\": %zu, \"first\": \"%s\"},\n",
                lock.requests, integral_cases, nonintegral_cases, diverged_after, lock.violations,
                lock.first.c_str());
    std::printf("  \"total_violations\": %zu\n}\n", total);
    return total ? 1 : 0;
}
