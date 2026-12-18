// Replay one S1-format page ID per line. This is a hit-count study, not a timer.
#include "cache.hpp"
#include <charconv>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <string>
#include <string_view>

namespace {
constexpr auto usage =
    "trace_replay --input FILE|- --capacity PAGES --window REQUESTS [--fixed-zero]";

struct Options {
    std::string input;
    int capacity = 0, window = 0;
    bool fixed = false;
};

Options parse(int argc, char **argv) {
    Options opt;
    for (int i = 1; i < argc; ++i) {
        std::string_view key = argv[i];
        if (key == "--fixed-zero" && !opt.fixed) {
            opt.fixed = true;
            continue;
        }
        if (++i == argc)
            throw std::invalid_argument(usage);
        std::string_view arg = argv[i];
        if (key == "--input" && opt.input.empty() && !arg.empty()) {
            opt.input = arg;
            continue;
        }
        int n = 0;
        auto result = std::from_chars(arg.begin(), arg.end(), n);
        if (result.ec != std::errc{} || result.ptr != arg.end() || n <= 0)
            throw std::invalid_argument(usage);
        if (key == "--capacity" && !opt.capacity)
            opt.capacity = n;
        else if (key == "--window" && !opt.window)
            opt.window = n;
        else
            throw std::invalid_argument(usage);
    }
    if (opt.input.empty() || !opt.capacity || !opt.window)
        throw std::invalid_argument(usage);
    return opt;
}

// A row must be complete on its own line. Do not borrow fields from the next row.
Id parse_row(std::string_view line, std::size_t number) {
    auto bad = [number] {
        return std::runtime_error("expected nonnegative page ID followed by 1 0 0 at line " +
                                  std::to_string(number));
    };
    auto skip = [&line] {
        auto n = line.find_first_not_of(" \t\r");
        line.remove_prefix(std::min(n, line.size()));
    };
    auto field = [&] {
        skip();
        int value = 0;
        if (line.empty() || line.front() < '0' || line.front() > '9')
            throw bad();
        auto end = line.data() + line.size();
        auto r = std::from_chars(line.data(), end, value);
        if (r.ec != std::errc{} ||
            (r.ptr != end && *r.ptr != ' ' && *r.ptr != '\t' && *r.ptr != '\r'))
            throw bad();
        line.remove_prefix(r.ptr - line.data());
        return value;
    };
    Id id = field();
    if (field() != 1 || field() != 0 || field() != 0)
        throw bad();
    skip();
    if (!line.empty())
        throw bad();
    return id;
}

std::vector<Id> read_trace(std::istream &input) {
    std::vector<Id> trace;
    std::string line;
    while (std::getline(input, line))
        trace.push_back(parse_row(line, trace.size() + 1));
    if (input.bad() || !input.eof())
        throw std::runtime_error("trace read failed");
    if (trace.empty())
        throw std::runtime_error("empty trace");
    return trace;
}

// Sequential replays keep only one policy in memory. State spans window boundaries.
void replay(const std::vector<Id> &trace, const Options &opt, const char *name, Policy &&policy) {
    auto *arc = dynamic_cast<ARC *>(&policy);
    for (std::size_t start = 0; start < trace.size();) {
        auto end = std::min(trace.size(), start + opt.window);
        std::size_t hits = 0, b1 = 0, b2 = 0, changes = 0;
        for (auto i = start; i < end; ++i) {
            auto id = trace[i];
            if (arc) {
                b1 += arc->contains(ARC::B1, id);
                b2 += arc->contains(ARC::B2, id);
            }
            double before = arc ? arc->target() : 0;
            hits += policy.access(id);
            if (arc)
                changes += before != arc->target();
        }
        std::cout << name << ',' << opt.capacity << ',' << start << ',' << end - start << ','
                  << hits << ',' << end - start - hits << ',' << policy.resident() << ','
                  << policy.ghosts() << ',';
        if (arc)
            std::cout << arc->target() << ',' << changes << ',' << b1 << ',' << b2;
        else
            std::cout << "NA,NA,NA,NA";
        std::cout << '\n';
        start = end;
    }
    if (arc && !arc->valid())
        throw std::runtime_error("invalid final ARC state");
}
} // namespace

int main(int argc, char **argv) try {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    auto opt = parse(argc, argv);
    std::ifstream file;
    if (opt.input != "-") {
        file.open(opt.input);
        if (!file)
            throw std::runtime_error("cannot open " + opt.input);
    }
    const auto trace = read_trace(opt.input == "-" ? std::cin : file);
    std::cout << std::setprecision(std::numeric_limits<double>::max_digits10)
              << "policy,capacity,start,requests,hits,misses,resident_end,ghosts_end,"
                 "p_end,p_changes,b1_matches,b2_matches\n";
    replay(trace, opt, "LRU", LRU(opt.capacity));
    replay(trace, opt, "Integer", ARC(opt.capacity, ARC::Tuning::Integer));
    replay(trace, opt, "Fractional", ARC(opt.capacity, ARC::Tuning::Fractional));
    if (opt.fixed)
        replay(trace, opt, "Fixed0", ARC(opt.capacity, ARC::Tuning::FixedZero));
    if (!std::cout.flush())
        throw std::runtime_error("output write failed");
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
