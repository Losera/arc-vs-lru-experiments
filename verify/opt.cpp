// Belady/OPT hit counts, written independently of experiments/cache.hpp.
// usage: opt TRACE CAP[,CAP...]
// Prints CSV: variant,capacity,requests,distinct,hits,misses
//   demand: every miss is inserted; when full, evict the resident page whose next
//           use is farthest (Belady's MIN in the demand-paging model, the model in
//           which LRU and ARC operate, so it bounds both).
//   bypass: a missed page may be left out of the cache when its own next use is
//           farther than every resident's (the cache-with-bypass optimum; >= demand).
// Max-heap of (next_use, page) with lazy deletion: an entry is live only if the page
// is resident and the entry's next_use equals the page's current next_use.
#include "trace_io.hpp"
#include <cstdio>
#include <queue>
#include <utility>

namespace {
std::size_t run(const std::vector<std::int32_t> &page, const std::vector<std::int64_t> &next,
                std::size_t distinct, std::size_t cap, bool bypass) {
    std::vector<char> resident(distinct, 0);
    std::vector<std::int64_t> current(distinct, -1);
    std::priority_queue<std::pair<std::int64_t, std::int32_t>> heap;
    std::size_t size = 0, hits = 0;
    auto live_top = [&]() {
        while (!heap.empty()) {
            auto [nu, x] = heap.top();
            if (resident[x] && current[x] == nu)
                return true;
            heap.pop();
        }
        return false;
    };
    for (std::size_t i = 0; i < page.size(); ++i) {
        const auto x = page[i];
        const auto nu = next[i];
        if (resident[x]) {
            ++hits;
            current[x] = nu;
            heap.emplace(nu, x);
            continue;
        }
        if (size == cap) {
            if (!live_top())
                throw std::runtime_error("heap empty while cache full");
            if (bypass && nu >= heap.top().first)
                continue; // keep the cache as is; the new page is the farthest
            auto victim = heap.top().second;
            heap.pop();
            resident[victim] = 0;
            --size;
        }
        resident[x] = 1;
        current[x] = nu;
        heap.emplace(nu, x);
        ++size;
    }
    return hits;
}
} // namespace

int main(int argc, char **argv) try {
    if (argc != 3)
        throw std::runtime_error("usage: opt TRACE CAP[,CAP...]");
    const auto raw = vtrace::load(argv[1]);
    std::size_t distinct = 0;
    const auto page = vtrace::densify(raw, distinct);
    const auto n = page.size();
    // next[i] = index of the next request to the same page, or n + (unique tag) if none.
    // Never-again pages get distinct "infinite" values so every comparison is strict.
    std::vector<std::int64_t> next(n);
    std::vector<std::int64_t> seen(distinct, -1);
    for (std::size_t k = n; k-- > 0;) {
        const auto x = page[k];
        next[k] = seen[x] >= 0 ? seen[x] : static_cast<std::int64_t>(n) + x;
        seen[x] = static_cast<std::int64_t>(k);
    }
    std::printf("variant,capacity,requests,distinct,hits,misses\n");
    for (auto cap : vtrace::parse_list(argv[2])) {
        for (bool bypass : {false, true}) {
            auto hits = run(page, next, distinct, cap, bypass);
            std::printf("%s,%zu,%zu,%zu,%zu,%zu\n", bypass ? "bypass" : "demand", cap, n, distinct,
                        hits, n - hits);
        }
    }
    return 0;
} catch (const std::exception &e) {
    std::fprintf(stderr, "opt: %s\n", e.what());
    return 1;
}
