"""Compare warm repeated keys with a pool larger than the verifier cache."""

from pathlib import Path
import os, sys, statistics, time

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "rooms"), str(root / "web")]
from owner import ml_dsa_44, envelope
from proof import verify

os.environ["REFEREE"] = str(root / "target/release/referee")
keys = [ml_dsa_44.generate_keypair() for _ in range(64)]
for size in (1, 64):
    cases = [envelope({"type": "game.create"}, keys[i % size]) for i in range(1100)]
    times = []
    for case in cases:
        start = time.perf_counter_ns()
        assert verify(case, False)
        times.append((time.perf_counter_ns() - start) / 1000)
    measured = times[100:]
    print(
        size,
        "keys, median / p95 us",
        round(statistics.median(measured), 1),
        round(sorted(measured)[949], 1),
    )
