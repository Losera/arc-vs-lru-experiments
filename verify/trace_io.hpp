// Strict reader for S1-format traces ("<page> 1 0 0" per line, optional CR).
// Written for the verification suite; shares no code with experiments/.
#pragma once
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

namespace vtrace {

inline std::vector<std::int32_t> parse(const std::string &data) {
    std::vector<std::int32_t> ids;
    std::size_t i = 0, n = data.size(), line = 0;
    auto fail = [&line](const char *why) {
        throw std::runtime_error(std::string("bad trace line ") + std::to_string(line) + ": " + why);
    };
    auto number = [&](std::int64_t &out) {
        if (i >= n || data[i] < '0' || data[i] > '9')
            fail("expected digit");
        std::int64_t v = 0;
        while (i < n && data[i] >= '0' && data[i] <= '9') {
            v = v * 10 + (data[i] - '0');
            if (v > 2147483647)
                fail("page id out of int32 range");
            ++i;
        }
        out = v;
    };
    auto spaces = [&]() {
        std::size_t start = i;
        while (i < n && (data[i] == ' ' || data[i] == '\t'))
            ++i;
        if (i == start)
            fail("expected blank");
    };
    while (i < n) {
        ++line;
        std::int64_t id, a, b, c;
        number(id);
        spaces();
        number(a);
        spaces();
        number(b);
        spaces();
        number(c);
        if (a != 1 || b != 0 || c != 0)
            fail("expected fields 1 0 0");
        if (i < n && data[i] == '\r')
            ++i;
        if (i < n) {
            if (data[i] != '\n')
                fail("trailing characters");
            ++i;
        }
        ids.push_back(static_cast<std::int32_t>(id));
    }
    if (ids.empty())
        throw std::runtime_error("empty trace");
    return ids;
}

inline std::string slurp(const char *path) {
    std::FILE *f = std::string(path) == "-" ? stdin : std::fopen(path, "rb");
    if (!f)
        throw std::runtime_error(std::string("cannot open ") + path);
    std::string data;
    char buf[1 << 16];
    std::size_t got;
    while ((got = std::fread(buf, 1, sizeof buf, f)) > 0)
        data.append(buf, got);
    if (std::ferror(f))
        throw std::runtime_error("read error");
    if (f != stdin)
        std::fclose(f);
    return data;
}

inline std::vector<std::int32_t> load(const char *path) { return parse(slurp(path)); }

// Dense relabelling in order of first appearance: 0, 1, 2, ...
inline std::vector<std::int32_t> densify(const std::vector<std::int32_t> &ids, std::size_t &distinct) {
    std::unordered_map<std::int32_t, std::int32_t> map;
    map.reserve(ids.size() / 2);
    std::vector<std::int32_t> out(ids.size());
    for (std::size_t i = 0; i < ids.size(); ++i) {
        auto it = map.emplace(ids[i], static_cast<std::int32_t>(map.size())).first;
        out[i] = it->second;
    }
    distinct = map.size();
    return out;
}

inline std::vector<std::size_t> parse_list(const std::string &s) {
    std::vector<std::size_t> v;
    std::size_t pos = 0;
    while (pos <= s.size()) {
        auto comma = s.find(',', pos);
        if (comma == std::string::npos)
            comma = s.size();
        v.push_back(std::stoull(s.substr(pos, comma - pos)));
        pos = comma + 1;
    }
    return v;
}

} // namespace vtrace
