// Stream legal move sets from the same pinned Disservin checkout as perft.
#include "chess.hpp"
#include <iostream>
#include <random>
using namespace chess;
int main() {
    std::ios::sync_with_stdio(false);
    std::mt19937 rng(478);
    for (int count = 0; count < 2000000;) {
        Board board;
        for (int ply = 0; ply < 180 && count < 2000000; ++ply) {
            Movelist moves;
            movegen::legalmoves(moves, board);
            std::cout << board.getFen() << '\t';
            for (auto m : moves) std::cout << uci::moveToUci(m) << ' ';
            std::cout << '\n';
            ++count;
            if (!moves.size()) break;
            board.makeMove(moves[rng() % moves.size()]);
        }
    }
}
