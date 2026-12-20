"""Run from the directory containing the compiled engines. CSV to stdout."""

import csv, random, subprocess, sys, time

cases = [
    ("start", 5, 4865609, "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"),
    (
        "kiwipete",
        4,
        4085603,
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    ),
    ("endgame", 6, 11030083, "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"),
    (
        "promotion",
        5,
        15833292,
        "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    ),
]
names = sys.argv[1:] or [
    "previous",
    "uncached",
    "sanchess",
    "sf-perft",
    "eth-perft",
    "dis-perft",
    "giga-perft",
]
rng = random.Random(478)
procs = {
    name: subprocess.Popen(
        ["./" + name], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    for name in names
}
out = csv.writer(sys.stdout, lineterminator="\n")
out.writerow(["round", "engine", "case", "leaves", "ns"])
try:
    for i in range(10):
        rng.shuffle(names)
        for name in names:
            p = procs[name]
            for key, d, n, fen in cases:
                cmd = (
                    f"position fen {fen}\nperft {d}\n"
                    if name == "eth-perft"
                    else f"{d} {fen}\n"
                )
                t = time.perf_counter_ns()
                p.stdin.write(cmd)
                p.stdin.flush()
                got = p.stdout.readline().strip()
                ns = time.perf_counter_ns() - t
                if got != str(n):
                    raise ValueError((name, key, got, n))
                if i:
                    out.writerow([i, name, key, n, ns])
                sys.stdout.flush()
finally:
    for p in procs.values():
        p.terminate()
        p.wait()
