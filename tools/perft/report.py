"""Summarize checked CSV rows as millions of leaves per second."""

import csv, statistics, sys
from collections import defaultdict

rates = defaultdict(list)
with open(sys.argv[1]) as source:
    for r in csv.DictReader(source):
        rates[r["engine"], r["case"]].append(1000 * int(r["leaves"]) / int(r["ns"]))
cases = ["start", "kiwipete", "endgame", "promotion"]
for name, label in [
    ("giga-perft", "GigaChess"),
    (
        ("sanchess", "Sanchess Rules Engine 0.4")
        if ("sanchess", "start") in rates
        else ("senchess", "Senchess 0.2")
    ),
    ("sf-perft", "Stockfish"),
    ("dis-perft", "Disservin"),
    ("eth-perft", "Ethereal"),
    ("original", "Senchess 0.1"),
]:
    cells = []
    for case in cases:
        data = rates[name, case]
        if len(data) != 9:
            raise ValueError((name, case, len(data)))
        cells.append(f"{statistics.median(data):.1f}")
    print("| " + label + " | " + " | ".join(cells) + " |")
