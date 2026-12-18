// D7: Integer vs Fractional ARC in lockstep on a trace, observed only through
// experiments/cache.hpp's public API (access, contains, target, resident, ghosts, order).
// usage: divergence TRACE CAPACITY WINDOW OUT_WINDOWS_CSV OUT_FIRST_JSON
//
// Observer. ARC never reorders a list except by moving the requested page to the MRU
// end of T2, so the LRU end of each list is the oldest page that entered it and is
// still there. The observer keeps, per list, a queue of (page, stamp) entries in entry
// order (lazy deletion), and after each request asks contains() whether each list's
// oldest live page is still in that list. A page that left T1 is a T1 eviction (to B1
// if contains(B1), else deleted); likewise T2 -> B2; a page that left B1/B2 without
// being requested was deleted from history. After every request the observed sizes
// must equal resident() and ghosts(); at every window end the observed order of all
// four lists must equal order(). Any disagreement is counted as an observer anomaly.
#include "cache.hpp"
#include "trace_io.hpp"
#include <cmath>
#include <cstdio>
#include <deque>
#include <string>

namespace {
enum { NONE = -1 };
struct Rec {
    int part;
    std::uint32_t stamp;
};
struct Observer {
    ARC arc;
    std::unordered_map<std::int32_t, Rec> where;
    std::deque<std::pair<std::int32_t, std::uint32_t>> q[4];
    std::size_t size[4] = {0, 0, 0, 0};
    std::uint32_t clock = 0;
    std::size_t anomalies = 0;
    // per-request results
    int before = NONE;
    bool hit = false;
    double p_before = 0, p_after = 0;
    std::size_t sizes_before[4];
    int evicted_from = NONE; // T1 or T2 (resident page that left the cache)
    bool evicted_deleted = false;

    Observer(std::size_t c, ARC::Tuning t) : arc(c, t) { where.reserve(4 * c); }
    void enter(std::int32_t id, int part) {
        where[id] = Rec{part, ++clock};
        q[part].emplace_back(id, clock);
        ++size[part];
    }
    bool live_head(int part, std::int32_t &id) {
        while (!q[part].empty()) {
            auto [x, st] = q[part].front();
            auto it = where.find(x);
            if (it != where.end() && it->second.part == part && it->second.stamp == st) {
                id = x;
                return true;
            }
            q[part].pop_front();
        }
        return false;
    }
    void step(std::int32_t id) {
        before = NONE;
        for (int part = 0; part < 4 && before == NONE; ++part)
            if (arc.contains(static_cast<ARC::Part>(part), id))
                before = part;
        for (int k = 0; k < 4; ++k)
            sizes_before[k] = size[k];
        p_before = arc.target();
        hit = arc.access(id);
        p_after = arc.target();
        evicted_from = NONE;
        evicted_deleted = false;
        if (before != NONE)
            --size[before];
        enter(id, before == NONE ? ARC::T1 : ARC::T2);
        const int expect = before == NONE ? ARC::T1 : ARC::T2;
        if (!arc.contains(static_cast<ARC::Part>(expect), id))
            ++anomalies;
        for (int part : {ARC::T1, ARC::T2, ARC::B1, ARC::B2}) {
            std::int32_t h;
            while (live_head(part, h) && !arc.contains(static_cast<ARC::Part>(part), h)) {
                --size[part];
                q[part].pop_front();
                if (part == ARC::T1 || part == ARC::T2) {
                    if (evicted_from != NONE)
                        ++anomalies; // ARC evicts at most one resident page per request
                    evicted_from = part;
                    const auto ghost = part == ARC::T1 ? ARC::B1 : ARC::B2;
                    if (arc.contains(ghost, h))
                        enter(h, ghost);
                    else {
                        where.erase(h);
                        evicted_deleted = true;
                    }
                } else
                    where.erase(h);
            }
        }
        if (size[ARC::T1] + size[ARC::T2] != arc.resident() ||
            size[ARC::B1] + size[ARC::B2] != arc.ghosts())
            ++anomalies;
    }
    // Full comparison with order(); O(c), called at window ends only.
    void audit() {
        for (int part = 0; part < 4; ++part) {
            std::vector<std::int32_t> mine;
            for (auto [x, st] : q[part]) {
                auto it = where.find(x);
                if (it != where.end() && it->second.part == part && it->second.stamp == st)
                    mine.push_back(x);
            }
            auto theirs = arc.order(part); // MRU first
            std::vector<std::int32_t> rev(theirs.rbegin(), theirs.rend());
            if (mine != rev || mine.size() != size[part])
                ++anomalies;
        }
    }
};

const char *part_name(int p) {
    static const char *n[] = {"T1", "T2", "B1", "B2"};
    return p == NONE ? "none" : n[p];
}

std::string context(const Observer &o, const char *name) {
    char buf[512];
    const auto *s = o.sizes_before;
    double ratio = 0;
    if (o.before == ARC::B1 || o.before == ARC::B2) {
        const double own = static_cast<double>(s[o.before]);
        const double other = static_cast<double>(s[o.before == ARC::B1 ? ARC::B2 : ARC::B1]);
        ratio = other / own;
    }
    std::snprintf(buf, sizeof buf,
                  "\"%s\": {\"list_before\": \"%s\", \"hit\": %s, \"p_before\": %.17g, "
                  "\"p_after\": %.17g, \"T1\": %zu, \"T2\": %zu, \"B1\": %zu, \"B2\": %zu, "
                  "\"ghost_ratio_other_over_own\": %.17g, \"evicted_from\": \"%s\"}",
                  name, part_name(o.before), o.hit ? "true" : "false", o.p_before, o.p_after, s[0], s[1],
                  s[2], s[3], ratio, part_name(o.evicted_from));
    return buf;
}
} // namespace

int main(int argc, char **argv) try {
    if (argc != 6)
        throw std::runtime_error("usage: divergence TRACE CAP WINDOW OUT_CSV OUT_JSON");
    const auto ids = vtrace::load(argv[1]);
    const std::size_t cap = std::stoull(argv[2]), window = std::stoull(argv[3]);
    Observer a(cap, ARC::Tuning::Integer), b(cap, ARC::Tuning::Fractional);
    std::unordered_map<std::int32_t, char> seen;
    seen.reserve(ids.size());
    std::FILE *csv = std::fopen(argv[4], "w");
    if (!csv)
        throw std::runtime_error("cannot write csv");
    std::fprintf(csv, "window,start,requests,hits_int,hits_frac,frac_only_hits,int_only_hits,"
                      "t1_hits_int,t1_hits_frac,t2_hits_int,t2_hits_frac,"
                      "b1_hits_int,b1_hits_frac,b2_hits_int,b2_hits_frac,"
                      "evict_T1_int,evict_T1_frac,evict_T2_int,evict_T2_frac,"
                      "deleted_T1_int,deleted_T1_frac,p_changes_int,p_changes_frac,"
                      "mean_p_int,mean_p_frac,mean_abs_dp,p_end_int,p_end_frac,"
                      "t1_end_int,t1_end_frac,compulsory_misses,"
                      "noncompulsory_misses_int,noncompulsory_misses_frac\n");
    long long first_p = -1, first_hit = -1;
    std::string first_p_ctx, first_hit_ctx;
    long long total_frac_only = 0, total_int_only = 0, total_compulsory = 0;
    std::size_t total_hits[2] = {0, 0};
    for (std::size_t start = 0, w = 1; start < ids.size(); start += window, ++w) {
        const auto end = std::min(ids.size(), start + window);
        std::size_t hits[2] = {0, 0}, only[2] = {0, 0}, t1h[2] = {0, 0}, t2h[2] = {0, 0},
                    b1h[2] = {0, 0}, b2h[2] = {0, 0}, e1[2] = {0, 0}, e2[2] = {0, 0}, del1[2] = {0, 0},
                    pch[2] = {0, 0}, compulsory = 0;
        double sum_p[2] = {0, 0}, sum_dp = 0;
        for (auto i = start; i < end; ++i) {
            const auto id = ids[i];
            compulsory += seen.emplace(id, 1).second;
            Observer *o[2] = {&a, &b};
            for (int k = 0; k < 2; ++k) {
                o[k]->step(id);
                hits[k] += o[k]->hit;
                t1h[k] += o[k]->before == ARC::T1;
                t2h[k] += o[k]->before == ARC::T2;
                b1h[k] += o[k]->before == ARC::B1;
                b2h[k] += o[k]->before == ARC::B2;
                e1[k] += o[k]->evicted_from == ARC::T1;
                e2[k] += o[k]->evicted_from == ARC::T2;
                del1[k] += o[k]->evicted_from == ARC::T1 && o[k]->evicted_deleted;
                pch[k] += o[k]->p_after != o[k]->p_before;
                sum_p[k] += o[k]->p_after;
            }
            only[1] += b.hit && !a.hit;
            only[0] += a.hit && !b.hit;
            sum_dp += std::fabs(b.p_after - a.p_after);
            if (first_p < 0 && a.p_after != b.p_after) {
                first_p = static_cast<long long>(i);
                first_p_ctx = context(a, "Integer") + ", " + context(b, "Fractional");
            }
            if (first_hit < 0 && a.hit != b.hit) {
                first_hit = static_cast<long long>(i);
                first_hit_ctx = context(a, "Integer") + ", " + context(b, "Fractional");
            }
        }
        a.audit();
        b.audit();
        const auto n = end - start;
        total_frac_only += static_cast<long long>(only[1]);
        total_int_only += static_cast<long long>(only[0]);
        total_compulsory += static_cast<long long>(compulsory);
        total_hits[0] += hits[0];
        total_hits[1] += hits[1];
        std::fprintf(csv,
                     "%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,"
                     "%zu,%zu,%zu,%zu,%.6f,%.6f,%.6f,%.17g,%.17g,%zu,%zu,%zu,%zu,%zu\n",
                     w, start, n, hits[0], hits[1], only[1], only[0], t1h[0], t1h[1], t2h[0], t2h[1],
                     b1h[0], b1h[1], b2h[0], b2h[1], e1[0], e1[1], e2[0], e2[1], del1[0], del1[1],
                     pch[0], pch[1], sum_p[0] / n, sum_p[1] / n, sum_dp / n, a.arc.target(),
                     b.arc.target(), a.size[ARC::T1], b.size[ARC::T1], compulsory,
                     n - hits[0] - compulsory, n - hits[1] - compulsory);
    }
    std::fclose(csv);
    std::FILE *js = std::fopen(argv[5], "w");
    if (!js)
        throw std::runtime_error("cannot write json");
    auto window_of = [window](long long i) { return i < 0 ? -1 : i / static_cast<long long>(window) + 1; };
    std::fprintf(js,
                 "{\n  \"capacity\": %zu,\n  \"requests\": %zu,\n  \"index_base\": \"0-based request "
                 "index; window is 1-based\",\n"
                 "  \"hits_int\": %zu,\n  \"hits_frac\": %zu,\n  \"frac_only_hits\": %lld,\n"
                 "  \"int_only_hits\": %lld,\n  \"net_frac_minus_int\": %lld,\n"
                 "  \"compulsory_misses\": %lld,\n"
                 "  \"noncompulsory_misses_int\": %lld,\n  \"noncompulsory_misses_frac\": %lld,\n"
                 "  \"observer_anomalies\": {\"Integer\": %zu, \"Fractional\": %zu},\n"
                 "  \"first_p_divergence\": {\"request\": %lld, \"window\": %lld, \"page\": %d, %s},\n"
                 "  \"first_hit_divergence\": {\"request\": %lld, \"window\": %lld, \"page\": %d, %s}\n}\n",
                 cap, ids.size(), total_hits[0], total_hits[1], total_frac_only, total_int_only,
                 total_frac_only - total_int_only, total_compulsory,
                 static_cast<long long>(ids.size() - total_hits[0]) - total_compulsory,
                 static_cast<long long>(ids.size() - total_hits[1]) - total_compulsory, a.anomalies,
                 b.anomalies, first_p, window_of(first_p), first_p >= 0 ? ids[first_p] : -1,
                 first_p_ctx.empty() ? "\"none\": true" : first_p_ctx.c_str(), first_hit,
                 window_of(first_hit), first_hit >= 0 ? ids[first_hit] : -1,
                 first_hit_ctx.empty() ? "\"none\": true" : first_hit_ctx.c_str());
    std::fclose(js);
    return 0;
} catch (const std::exception &e) {
    std::fprintf(stderr, "divergence: %s\n", e.what());
    return 1;
}
