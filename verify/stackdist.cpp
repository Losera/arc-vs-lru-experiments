// LRU hit counts for many capacities in one pass (Mattson et al. 1970 stack
// distances), written independently of experiments/cache.hpp.
// usage: stackdist TRACE CAP[,CAP...] WINDOW
// A Fenwick tree over time positions holds a 1 at the most recent access time of
// every page. For a request at time t to a page last seen at time s, the LRU stack
// distance is 1 + (number of marks strictly between s and t): the distinct pages
// touched since s, plus the page itself. An LRU cache of capacity C hits iff the
// distance is <= C (inclusion property).
// Prints CSV: capacity,window,start,requests,hits   (window = -1 is the total row)
#include "trace_io.hpp"
#include <cstdio>

namespace {
struct Fenwick {
    std::vector<std::int32_t> t;
    explicit Fenwick(std::size_t n) : t(n + 1, 0) {}
    void add(std::size_t i, std::int32_t v) {
        for (++i; i < t.size(); i += i & (~i + 1))
            t[i] += v;
    }
    std::int64_t prefix(std::size_t i) const { // sum of [0, i)
        std::int64_t s = 0;
        for (; i > 0; i -= i & (~i + 1))
            s += t[i];
        return s;
    }
};
} // namespace

int main(int argc, char **argv) try {
    if (argc != 4)
        throw std::runtime_error("usage: stackdist TRACE CAP[,CAP...] WINDOW");
    const auto raw = vtrace::load(argv[1]);
    std::size_t distinct = 0;
    const auto page = vtrace::densify(raw, distinct);
    const auto caps = vtrace::parse_list(argv[2]);
    const std::size_t window = std::stoull(argv[3]);
    const std::size_t n = page.size(), windows = (n + window - 1) / window;
    std::vector<std::vector<std::size_t>> hits(caps.size(), std::vector<std::size_t>(windows, 0));
    Fenwick marks(n);
    std::vector<std::int64_t> last(distinct, -1);
    for (std::size_t t = 0; t < n; ++t) {
        const auto x = page[t];
        if (last[x] >= 0) {
            const auto s = static_cast<std::size_t>(last[x]);
            const auto distance = 1 + marks.prefix(t) - marks.prefix(s + 1);
            for (std::size_t k = 0; k < caps.size(); ++k)
                if (distance <= static_cast<std::int64_t>(caps[k]))
                    ++hits[k][t / window];
            marks.add(s, -1);
        }
        marks.add(t, 1);
        last[x] = static_cast<std::int64_t>(t);
    }
    std::printf("capacity,window,start,requests,hits\n");
    for (std::size_t k = 0; k < caps.size(); ++k) {
        std::size_t total = 0;
        for (std::size_t w = 0; w < windows; ++w) {
            const auto start = w * window, size = std::min(window, n - start);
            std::printf("%zu,%zu,%zu,%zu,%zu\n", caps[k], w, start, size, hits[k][w]);
            total += hits[k][w];
        }
        std::printf("%zu,-1,0,%zu,%zu\n", caps[k], n, total);
    }
    return 0;
} catch (const std::exception &e) {
    std::fprintf(stderr, "stackdist: %s\n", e.what());
    return 1;
}
