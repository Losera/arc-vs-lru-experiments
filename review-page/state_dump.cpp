// Prints the full ARC state after every request, using the real Worked/cache.hpp.
// build: c++ -std=c++17 -O1 -I<Worked> state_dump.cpp -o state_dump
// usage: state_dump <capacity> <Integer|Fractional|FixedZero|LRU> < ids (one per line)
// line:  hit p T1 | T2 | B1 | B2      (lists MRU first, space separated)
#include "cache.hpp"
#include <iostream>
#include <memory>
#include <string>

int main(int argc, char **argv) {
    if (argc != 3)
        return 2;
    const std::size_t c = std::stoul(argv[1]);
    const std::string mode = argv[2];
    auto print = [](const std::vector<Id> &v) {
        for (Id id : v)
            std::cout << ' ' << id;
    };
    if (mode == "LRU") {
        LRU lru(c);
        for (Id id; std::cin >> id;) {
            std::cout << lru.access(id) << " NA";
            print(lru.order());
            std::cout << '\n';
        }
        return 0;
    }
    const auto tuning = mode == "Fractional" ? ARC::Tuning::Fractional
                        : mode == "FixedZero" ? ARC::Tuning::FixedZero
                                              : ARC::Tuning::Integer;
    ARC arc(c, tuning);
    std::cout.precision(17);
    for (Id id; std::cin >> id;) {
        std::cout << arc.access(id) << ' ' << arc.target();
        for (int part = 0; part < 4; ++part) {
            if (part)
                std::cout << " |";
            print(arc.order(part));
        }
        std::cout << '\n';
    }
}
