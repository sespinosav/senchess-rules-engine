"""Measure native active boards. Run on macOS with the release example built."""

import subprocess, re

print("games,moves,moves_s,p50_ns,p95_ns,p99_ns,peak_rss_bytes")
for n in [1000, 10000, 100000]:
    p = subprocess.run(
        ["/usr/bin/time", "-l", "target/release/examples/capacity", str(n)],
        check=True,
        capture_output=True,
        text=True,
    )
    rss = re.search(r"(\d+)\s+maximum resident set size", p.stderr)[1]
    print(p.stdout.strip() + "," + rss, flush=True)
