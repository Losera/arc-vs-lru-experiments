#pragma once
// Test-only, literal model of Megiddo & Modha, FAST 2003, Fig. 4.
// Vectors run from oldest to newest. Lookups are linear and there is no index.
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <vector>

class ReferenceARC {
    using Queue = std::vector<int>;
    int capacity;
    double target = 0;
    bool adaptive, fractional;
    Queue recent, reused, recent_history, reused_history;

    static bool has(const Queue &q, int id) { return std::find(q.begin(), q.end(), id) != q.end(); }
    static void drop_oldest(Queue &q) {
        if (q.empty())
            throw std::logic_error("empty reference queue");
        q.erase(q.begin());
    }
    static void remove(Queue &q, int id) { q.erase(std::remove(q.begin(), q.end(), id), q.end()); }
    void make_room(int incoming) {
        const int n = static_cast<int>(recent.size());
        bool take_recent = n > target || (n == target && n > 0 && has(reused_history, incoming));
        Queue &victim = take_recent ? recent : reused;
        Queue &history = take_recent ? recent_history : reused_history;
        history.push_back(victim.at(0));
        drop_oldest(victim);
    }

public:
    explicit ReferenceARC(int c, bool tune = true, bool fractions = false)
        : capacity(c), adaptive(tune), fractional(fractions) {}
    double p() const { return target; }
    std::array<Queue, 4> order() const {
        std::array<Queue, 4> result{recent, reused, recent_history, reused_history};
        for (auto &q : result)
            std::reverse(q.begin(), q.end());
        return result;
    }
    bool access(int id) {
        if (has(recent, id) || has(reused, id)) {
            remove(recent, id);
            remove(reused, id);
            reused.push_back(id);
            return true;
        }
        const int a = static_cast<int>(recent_history.size());
        const int b = static_cast<int>(reused_history.size());
        if (has(recent_history, id) || has(reused_history, id)) {
            if (adaptive) {
                const bool in_first = has(recent_history, id);
                double change =
                    in_first ? (a >= b ? 1 : double(b) / a) : -(b >= a ? 1 : double(a) / b);
                target += fractional ? change : std::trunc(change);
                if (target < 0)
                    target = 0;
                if (target > capacity)
                    target = capacity;
            }
            make_room(id);
            remove(recent_history, id);
            remove(reused_history, id);
            reused.push_back(id);
            return false;
        }
        if (static_cast<int>(recent.size() + reused.size()) == capacity) {
            if (static_cast<int>(recent.size()) == capacity) {
                drop_oldest(recent);
            } else {
                if (static_cast<int>(recent.size()) + a == capacity)
                    drop_oldest(recent_history);
                else if (a + b == capacity)
                    drop_oldest(reused_history);
                make_room(id);
            }
        }
        recent.push_back(id);
        return false;
    }
};
