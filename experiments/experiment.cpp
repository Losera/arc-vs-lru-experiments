// Replay the four traces from the presentation, with both scan boundaries labeled.
#include "cache.hpp"
#include <array>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <random>
#include <string>

using Trace = std::vector<Id>;
using Clock = std::chrono::steady_clock;
constexpr int window_size = 1000;
constexpr int windows = 12;
constexpr int repetitions = 9;
using Samples = std::array<double, repetitions>;

Trace workload(const std::string &name, unsigned seed) {
    std::mt19937 rng(seed);
    Trace trace;
    for (int i = 0; i < windows * window_size; ++i) {
        if (name == "locality")
            trace.push_back(static_cast<int>(rng() % 12));
        else if (name == "scan") {
            // Unique IDs during the scan. Only hot lookups advance the generator.
            trace.push_back(i >= 4000 && i < 8000 ? 1000 + i : static_cast<int>(rng() % 12));
        } else if (name == "uniform")
            trace.push_back(static_cast<int>(rng() % 256));
        else if (name == "shift")
            trace.push_back(static_cast<int>(rng() % 12) + (i >= 6000 ? 100 : 0));
        else
            throw std::invalid_argument("unknown workload");
    }
    return trace;
}

struct Result {
    int hits = 0;
    std::array<int, windows> counts{};
    std::size_t resident, ghosts;
    Samples times{};

    Result(const Trace &trace, Policy &policy) {
        for (std::size_t i = 0; i < trace.size(); ++i) {
            bool hit = policy.access(trace[i]);
            hits += hit;
            counts.at(i / window_size) += hit;
        }
        resident = policy.resident();
        ghosts = policy.ghosts();
    }

    void measure(const Trace &trace, Policy &fresh, int rep) {
        int n = 0;
        auto start = Clock::now();
        for (int id : trace)
            n += fresh.access(id);
        auto stop = Clock::now();
        if (n != hits)
            throw std::logic_error("timed replay hit count changed");
        times[rep] = std::chrono::duration<double, std::nano>(stop - start).count() / trace.size();
    }

    void write(const std::string &name, unsigned seed, int cap, const char *policy) const {
        auto sorted = times;
        std::sort(sorted.begin(), sorted.end());
        int size = windows * window_size;
        std::cout << name << ',' << seed << ',' << cap << ',' << policy << ',' << size << ','
                  << hits << ',' << std::fixed << std::setprecision(6) << double(hits) / size
                  << ',';
        if (name == "scan")
            std::cout << window_size - counts[4] << ',' << window_size - counts[8];
        else if (name == "shift")
            std::cout << window_size - counts[6] << ",NA";
        else
            std::cout << "NA,NA";
        std::cout << ',' << resident << ',' << ghosts << ',' << std::setprecision(3)
                  << sorted[repetitions / 2] << ',';
        for (int i = 0; i < windows; ++i)
            std::cout << (i ? ";" : "") << counts[i];
        std::cout << ',';
        for (int i = 0; i < repetitions; ++i)
            std::cout << (i ? ";" : "") << times[i];
        std::cout << '\n';
    }
};

int main() {
    std::cout << "workload,seed,capacity,policy,requests,hits,hit_rate,post_boundary_misses,"
                 "return_misses,final_resident,final_ghosts,median_ns,windows,samples_ns\n";
    for (const std::string name : {"locality", "scan", "uniform", "shift"}) {
        for (unsigned seed : {11u, 22u, 33u}) {
            const auto trace = workload(name, seed);
            for (int cap : {16, 64}) {
                LRU lru(cap);
                ARC arc(cap);
                Result l(trace, lru), a(trace, arc);
                for (int rep = 0; rep < repetitions; ++rep) {
                    LRU fresh_lru(cap);
                    ARC fresh_arc(cap);
                    if (rep % 2 == 0)
                        l.measure(trace, fresh_lru, rep);
                    a.measure(trace, fresh_arc, rep);
                    if (rep % 2 != 0)
                        l.measure(trace, fresh_lru, rep);
                }
                l.write(name, seed, cap, "LRU");
                a.write(name, seed, cap, "ARC");
            }
        }
    }
}
