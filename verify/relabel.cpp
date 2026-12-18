// D4(b): apply a seeded random bijection to the page IDs of an S1-format stream.
// usage: zstd -dc S1.lis.zst | relabel SEED > relabelled   (stdin -> stdout)
// Each distinct page ID (in order of first appearance) is mapped to a distinct value
// drawn from [0, 2^31 - 1) by splitmix64 with rejection of repeats, so the map is
// injective on the trace and the output has exactly the input's equality structure.
// Prints "relabel: seed=.. requests=.. distinct=.. changed=.." to stderr.
#include "trace_io.hpp"
#include <cinttypes>
#include <cstdio>
#include <unordered_set>

namespace {
std::uint64_t splitmix64(std::uint64_t &state) {
    std::uint64_t z = (state += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}
} // namespace

int main(int argc, char **argv) try {
    if (argc != 2)
        throw std::runtime_error("usage: relabel SEED < trace > trace");
    std::uint64_t state = std::stoull(argv[1]);
    const auto ids = vtrace::load("-");
    std::unordered_map<std::int32_t, std::int32_t> map;
    std::unordered_set<std::int32_t> used;
    map.reserve(ids.size() / 2);
    used.reserve(ids.size() / 2);
    std::size_t changed = 0;
    std::string out;
    out.reserve(ids.size() * 16);
    char line[32];
    for (auto id : ids) {
        auto it = map.find(id);
        if (it == map.end()) {
            std::int32_t fresh;
            do
                fresh = static_cast<std::int32_t>(splitmix64(state) % 2147483647ULL);
            while (!used.insert(fresh).second);
            it = map.emplace(id, fresh).first;
            changed += fresh != id;
        }
        int len = std::snprintf(line, sizeof line, "%" PRId32 " 1 0 0\n", it->second);
        out.append(line, static_cast<std::size_t>(len));
    }
    if (std::fwrite(out.data(), 1, out.size(), stdout) != out.size() || std::fflush(stdout))
        throw std::runtime_error("write failed");
    std::fprintf(stderr, "relabel: seed=%s requests=%zu distinct=%zu changed=%zu\n", argv[1],
                 ids.size(), map.size(), changed);
    return 0;
} catch (const std::exception &e) {
    std::fprintf(stderr, "relabel: %s\n", e.what());
    return 1;
}
