// Controlled scan-return and permanent-shift experiments. Each row is one window.
#include "cache.hpp"
#include <iostream>
#include <numeric>
#include <random>
#include <string>

using Trace = std::vector<Id>;
constexpr int hot = 12;
constexpr int passes = 4;

// Fisher-Yates with rejection sampling keeps the seed-to-order mapping portable.
void permute(Trace &ids, std::mt19937 &rng) {
    for (unsigned i = ids.size(); i > 1; --i) {
        const auto limit = std::mt19937::max() - (std::mt19937::max() % i);
        auto draw = rng();
        while (draw >= limit)
            draw = rng();
        std::swap(ids[i - 1], ids[draw % i]);
    }
}

struct Run {
    std::string scenario;
    int capacity, scan, seed;
    Trace trace;

    Run(std::string kind, int c, int s, int key) : scenario(kind), capacity(c), scan(s), seed(key) {
        for (int i = 0; i < 2 * hot; ++i)
            trace.push_back(i % hot);
        for (int i = 0; i < scan; ++i)
            trace.push_back(1000 + i);
        std::mt19937 rng(seed);
        Trace ids(hot);
        for (int pass = 0; pass < passes; ++pass) {
            std::iota(ids.begin(), ids.end(), scenario == "shift" ? 100 : 0);
            if (scenario == "shuffled")
                permute(ids, rng);
            trace.insert(trace.end(), ids.begin(), ids.end());
        }
    }

    void replay(const std::string &name, Policy &policy) const {
        auto *arc = dynamic_cast<ARC *>(&policy);
        int start = 0;
        auto window = [&](const char *phase, int pass, int length) {
            int misses = 0, b1 = 0, b2 = 0, updates = 0;
            for (int i = start; i < start + length; ++i) {
                Id id = trace.at(i);
                if (arc) {
                    b1 += arc->contains(ARC::B1, id);
                    b2 += arc->contains(ARC::B2, id);
                }
                auto before = arc ? arc->target() : 0;
                misses += !policy.access(id);
                if (arc)
                    updates += arc->target() != before;
            }
            int retained = 0;
            if (arc) {
                for (int id = 0; id < hot; ++id)
                    retained += arc->contains(ARC::T1, id) || arc->contains(ARC::T2, id);
            } else {
                for (int id : dynamic_cast<LRU &>(policy).order())
                    retained += id >= 0 && id < hot;
            }
            std::cout << scenario << ',' << capacity << ',' << scan << ',' << seed << ',' << name
                      << ',' << phase << ',' << pass << ',' << start << ',' << length << ','
                      << misses << ',' << retained << ',' << policy.resident() << ','
                      << policy.ghosts() << ',';
            if (arc)
                std::cout << arc->target() << ',' << b1 << ',' << b2 << ',' << updates;
            else
                std::cout << "NA,NA,NA,NA";
            std::cout << ',';
            for (int i = start; i < start + length; ++i)
                std::cout << (i == start ? "" : ";") << trace[i];
            std::cout << '\n';
            start += length;
        };
        window("warmup", 0, 2 * hot);
        // Keep a zero-length row for a common pre-return snapshot, even with no scan.
        window("scan", 0, scan);
        for (int k = 1; k <= passes; ++k)
            window("post", k, hot);
        if (static_cast<std::size_t>(start) != trace.size())
            throw std::logic_error("incomplete trace");
    }

    void compare() const {
        LRU lru(capacity);
        ARC arc(capacity), fixed(capacity, ARC::Tuning::FixedZero);
        replay("LRU", lru);
        replay("ARC", arc);
        replay("Fixed0", fixed);
    }
};

int main() {
    std::cout
        << "scenario,capacity,scan_length,seed,policy,phase,pass,start,requests,"
           "misses,old_hot_end,resident_end,ghosts_end,p_end,b1_matches,b2_matches,p_changes,ids\n";
    for (int c : {16, 64}) {
        const int slack = c - hot;
        for (int s : {0, slack - 1, slack, slack + 1, c, 2 * c}) {
            Run("ordered", c, s, 0).compare();
            for (int seed = 1; seed <= 10; ++seed)
                Run("shuffled", c, s, seed).compare();
        }
        Run("shift", c, 0, 0).compare();
    }
}
