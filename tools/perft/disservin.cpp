#include "chess.hpp"
#include <iostream>
using namespace chess;
uint64_t visit(Board& board, int depth) {
    Movelist moves;
    movegen::legalmoves(moves, board);
    if (depth == 1) return moves.size();
    uint64_t n = 0;
    for (auto m : moves) {
        board.makeMove(m);
        n += visit(board, depth - 1);
        board.unmakeMove(m);
    }
    return n;
}
int main() {
    int depth;
    std::string fen;
    while (std::cin >> depth && std::getline(std::cin, fen)) {
        Board board(fen.substr(1));
        std::cout << visit(board, depth) << std::endl;
    }
}
