// D4(a): LRU inclusion on a trace, using experiments/cache.hpp's LRU.
// usage: inclusion TRACE CAP[,CAP...]   (capacities ascending)
// For every request and each consecutive pair (small, large), a hit at the small
// capacity must also be a hit at the large one. Prints CSV:
// small,large,requests,hits_small,hits_large,violations,first_violation
#include "cache.hpp"
#include "trace_io.hpp"
#include <cstdio>
#include <memory>

int main(int argc, char **argv) try {
    if (argc != 3)
        throw std::runtime_error("usage: inclusion TRACE CAP[,CAP...]");
    const auto ids = vtrace::load(argv[1]);
    const auto caps = vtrace::parse_list(argv[2]);
    std::vector<std::unique_ptr<LRU>> caches;
    for (auto c : caps)
        caches.push_back(std::make_unique<LRU>(c));
    const auto k = caps.size();
    std::vector<std::size_t> hits(k, 0), violations(k, 0);
    std::vector<long long> first(k, -1);
    std::vector<char> hit(k);
    for (std::size_t i = 0; i < ids.size(); ++i) {
        for (std::size_t j = 0; j < k; ++j) {
            hit[j] = caches[j]->access(ids[i]);
            hits[j] += hit[j];
        }
        for (std::size_t j = 0; j + 1 < k; ++j)
            if (hit[j] && !hit[j + 1]) {
                if (first[j] < 0)
                    first[j] = static_cast<long long>(i);
                ++violations[j];
            }
    }
    std::printf("small,large,requests,hits_small,hits_large,violations,first_violation\n");
    for (std::size_t j = 0; j + 1 < k; ++j)
        std::printf("%zu,%zu,%zu,%zu,%zu,%zu,%lld\n", caps[j], caps[j + 1], ids.size(), hits[j],
                    hits[j + 1], violations[j], first[j]);
    return 0;
} catch (const std::exception &e) {
    std::fprintf(stderr, "inclusion: %s\n", e.what());
    return 1;
}
