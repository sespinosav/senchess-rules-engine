#include "perft.h"
#include <iostream>

int main() {
    int depth;
    std::string fen;
    while (std::cin >> depth && std::getline(std::cin, fen)) {
        auto pos = std::make_unique<Stockfish::Position>();
        if (pos->set(fen.substr(1), false)) return 2;
        std::cout << Stockfish::Benchmark::perft<false>(*pos, depth) << std::endl;
    }
}
