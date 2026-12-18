#pragma once
#include <algorithm>
#include <cassert>
#include <cstddef>
#include <list>
#include <stdexcept>
#include <unordered_map>
#include <unordered_set>
#include <vector>

using Id = int;
class Policy {
public:
    // A copied index would refer to nodes owned by the source cache.
    Policy() = default;
    Policy(const Policy &) = delete;
    Policy &operator=(const Policy &) = delete;
    virtual ~Policy() = default;
    virtual bool access(Id) = 0;
    virtual std::size_t resident() const = 0;
    virtual std::size_t ghosts() const = 0;
};
class LRU final : public Policy {
    std::size_t capacity;
    std::list<Id> items;
    std::unordered_map<Id, std::list<Id>::iterator> index;

public:
    explicit LRU(std::size_t c) : capacity(c) {
        if (!c)
            throw std::invalid_argument("capacity must be positive");
    }
    bool access(Id id) override {
        auto it = index.find(id);
        if (it != index.end()) {
            items.splice(items.begin(), items, it->second);
            return true;
        }
        if (items.size() == capacity) {
            index.erase(items.back());
            items.pop_back();
        }
        items.push_front(id);
        index[id] = items.begin();
        return false;
    }
    std::size_t resident() const override { return items.size(); }
    std::size_t ghosts() const override { return 0; }
    std::vector<Id> order() const { return {items.begin(), items.end()}; }
};

// ARC paper Figure 4. Lists are ordered MRU at front, LRU at back.
// The default mode preserves the original project's integer ratio rule.
// Only the target update varies. The same replacement and history rules apply.
class ARC final : public Policy {
public:
    enum Part { T1, T2, B1, B2 };
    enum class Tuning { Integer, Fractional, FixedZero, Adaptive = Integer };

private:
    const Tuning tuning;
    using List = std::list<Id>;
    struct Entry {
        Part part;
        List::iterator pos;
    };
    const std::size_t c;
    double p = 0;
    List lists[4];
    std::unordered_map<Id, Entry> index;
    void erase_lru(Part from) {
        Id id = lists[from].back();
        lists[from].pop_back();
        index.erase(id);
    }
    void move(Id id, Part to) {
        auto it = index.find(id);
        Part from = it->second.part;
        lists[to].splice(lists[to].begin(), lists[from], it->second.pos);
        it->second.part = to;
        it->second.pos = lists[to].begin();
    }
    void insert(Id id, Part to) {
        lists[to].push_front(id);
        index.emplace(id, Entry{to, lists[to].begin()});
    }
    void adjust_target(Part source) {
        if (tuning == Tuning::FixedZero)
            return;
        const auto own = lists[source].size(); // At least one: the requested ghost.
        const auto other = lists[source == B1 ? B2 : B1].size();
        const double ratio = tuning == Tuning::Fractional ? static_cast<double>(other) / own
                                                          : static_cast<double>(other / own);
        const double step = std::max(1.0, ratio);
        p = std::clamp(p + (source == B1 ? step : -step), 0.0, static_cast<double>(c));
    }
    void replace(bool from_b2) {
        if (!lists[T1].empty() && (lists[T1].size() > p || (from_b2 && lists[T1].size() == p)))
            move(lists[T1].back(), B1);
        else {
            assert(!lists[T2].empty());
            move(lists[T2].back(), B2);
        }
    }

public:
    explicit ARC(std::size_t capacity, Tuning mode = Tuning::Integer) : tuning(mode), c(capacity) {
        if (!c)
            throw std::invalid_argument("capacity must be positive");
    }
    // Inspect before access, outside the timed replay. A ghost match is still a miss.
    bool contains(Part part, Id id) const {
        auto it = index.find(id);
        return it != index.end() && it->second.part == part;
    }
    bool access(Id id) override {
        auto it = index.find(id);
        if (it != index.end()) {
            Part part = it->second.part;
            if (part == T1 || part == T2) {
                move(id, T2);
                return true;
            }
            adjust_target(part);
            replace(part == B2);
            move(id, T2);
            return false;
        }
        const auto l1 = lists[T1].size() + lists[B1].size();
        const auto total = l1 + lists[T2].size() + lists[B2].size();
        if (l1 == c) {
            if (lists[T1].size() < c) {
                erase_lru(B1);
                replace(false);
            } else
                erase_lru(T1);
        } else if (l1 < c && total >= c) {
            if (total == 2 * c)
                erase_lru(B2);
            replace(false);
        }
        insert(id, T1);
        return false;
    }
    std::size_t resident() const override { return lists[T1].size() + lists[T2].size(); }
    std::size_t ghosts() const override { return lists[B1].size() + lists[B2].size(); }
    double target() const { return p; }
    std::vector<Id> order(int part) const { return {lists[part].begin(), lists[part].end()}; }
    bool valid() const {
        if (!(0 <= p && p <= c) || resident() > c || lists[T1].size() + lists[B1].size() > c ||
            resident() + ghosts() > 2 * c || index.size() != resident() + ghosts())
            return false;
        std::unordered_set<Id> seen;
        for (int n = 0; n < 4; ++n)
            for (auto it = lists[n].begin(); it != lists[n].end(); ++it) {
                if (!seen.insert(*it).second)
                    return false;
                auto found = index.find(*it);
                if (found == index.end() || found->second.part != n || found->second.pos != it)
                    return false;
            }
        return true;
    }
};
