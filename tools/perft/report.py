"""Build accessible, ranked figures and text from a verified seven-case run."""

from collections import defaultdict
import csv
import statistics
from pathlib import Path
import sys
from html import escape

out = Path(__file__).resolve().parents[2] / "docs"
names = {
    "senchess": "Senchess 1.0",
    "giga-perft": "GigaChess",
    "dis-perft": "Disservin",
    "sf-perft": "Stockfish",
    "eth-perft": "Ethereal",
}
titles = {
    "start": "Opening · D5",
    "kiwipete": "Kiwipete · D4",
    "endgame": "Endgame · D6",
    "promotion": "Promotion · D5",
    "tactics": "Tactics · D4",
    "middlegame": "Middlegame · D4",
    "deep": "Opening · D6",
}
expected = dict(
    zip(titles, [4865609, 4085603, 11030083, 15833292, 2103487, 3894594, 119060324])
)
rates = defaultdict(dict)
for row in csv.DictReader(open(sys.argv[1])):
    k = row["case"]
    assert int(row["leaves"]) == expected[k] and int(row["ns"]) > 0
    sub = rates[k, row["engine"]]
    i = int(row["round"])
    assert 1 <= i <= 9 and i not in sub
    sub[i] = expected[k] * 1000 / int(row["ns"])
assert len(rates) == 49 and all(len(r) == 9 for r in rates.values())
med = {pair: statistics.median(r.values()) for pair, r in rates.items()}
all_scores = {n: statistics.geometric_mean(med[k, n] for k in titles) for n in names}


def ranking(scores):
    return sorted(scores, key=scores.get, reverse=True)


def rect(x, y, w, h, fill, r=0):
    svg.append(
        f'<rect x="{x}" y="{y}" width="{w:.2f}" height="{h}" rx="{r}" fill="{fill}"/>'
    )


def text(x, y, value, size=21, color="#f6f5ef", weight=500, anchor="start"):
    svg.append(
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{escape(str(value))}</text>'
    )


gold = "#ffda88"
muted = "#b6c9df"
mint = "#81e4c3"


def begin(title, h, sub):
    svg.clear()
    svg.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 {h}" width="1080" height="{h}" role="img" aria-labelledby="title desc" font-family="Arial, Helvetica, sans-serif"><title id="title">{title}</title><desc id="desc">{sub}</desc>'
    )
    rect(0, 0, 1080, h, "#091528", 20)
    text(38, 44, "S E N C H E S S    /    R U L E S    E N G I N E", 16, gold, 700)
    text(1040, 44, "v1.0   /   APPLE A18 PRO", 16, muted, 700, "end")
    text(38, 98, title, 39, "#fff6df", 700)
    text(38, 135, sub, 21, muted)


def finish(name):
    (out / "diagrams" / (name + ".svg")).write_text("\n".join(svg + ["</svg>", ""]))


svg = []


def scores(k):
    return {n: med[k, n] for n in names}


wins = sum(ranking(scores(k))[0] == "senchess" for k in titles)
begin(
    "Legal move generation",
    605,
    "Geometric mean across seven tests   /   Million legal leaves per second   /   Higher is faster",
)
for i, n in enumerate(ranking(all_scores)):
    y = 169 + i * 74
    main = n == "senchess"
    c = gold if main else muted
    rect(28, y, 1024, 66, "#302c27" if main else "#12233a", 9)
    if main:
        rect(28, y, 6, 66, gold, 3)
    text(52, y + 42, f"0{i+1}", 21, c, 700)
    text(108, y + 42, names[n], 25, c, 700)
    rect(331, y + 25, 544, 16, "#263951", 8)
    rect(
        331,
        y + 25,
        544 * all_scores[n] / max(all_scores.values()),
        16,
        gold if main else "#83aedb",
        6,
    )
    text(1020, y + 43, f"{all_scores[n]:,.1f}", 28, c, 700, "end")
text(40, 574, f"Senchess led {wins} of 7 tests", 23, mint, 700)
text(
    1040, 574, "1 worker   /   9 timed rounds   /   20 Dec 2026", 20, muted, 500, "end"
)
finish("leaderboard")
begin(
    "Where the speed comes from",
    1060,
    "Median M leaves/s   /   Each panel runs from zero to its own fastest engine.",
)
rows = []
for i, (k, title) in enumerate(titles.items()):
    x = 28 + (i % 2) * 520
    y = 166 + (i // 2) * 220
    rect(x, y, 504, 205, "#12233a", 12)
    text(x + 18, y + 33, title, 23, "#fff6df", 700)
    s = scores(k)
    best = max((n for n in s if n != "senchess"), key=s.get)
    delta = (s["senchess"] / s[best] - 1) * 100
    text(
        x + 483,
        y + 32,
        f"{delta:+.1f}%",
        22,
        mint if delta >= 0 else "#ffaca4",
        700,
        "end",
    )
    for j, n in enumerate(ranking(s)):
        yy = y + 66 + j * 30
        c = gold if n == "senchess" else muted
        text(x + 18, yy, j + 1, 17, c)
        text(x + 44, yy, names[n], 19, c, 700 if n == "senchess" else 500)
        rect(
            x + 192,
            yy - 11,
            195 * s[n] / max(s.values()),
            9,
            gold if n == "senchess" else "#83aedb",
            3,
        )
        text(x + 483, yy, f"{s[n]:,.1f}", 19, c, 700, "end")
    rows.append(
        f'| {title} | **{s["senchess"]:,.1f}** | {s[best]:,.1f} | {delta:+.1f}% | {med[k,"previous"]:,.1f} | {med[k,"uncached"]:,.1f} |'
    )
for j, line in enumerate(
    [
        "Reading the chart",
        "D5 counts five half-moves ahead.",
        "Gold marks Senchess. The percentage",
        "compares it with the fastest rival.",
        "Every timed count must match the",
        "reference before it enters this chart.",
    ]
):
    text(
        570,
        861 + 29 * j,
        line,
        22 if not j else 20,
        gold if not j else muted,
        700 if not j else 500,
    )
finish("fixtures")
print(
    "Overall M leaves/s",
    [(names[n], round(all_scores[n], 1)) for n in ranking(all_scores)],
)
print("\n".join(rows))
begin(
    "Cost of a local move",
    480,
    "Four Rust workers   /   Ten moves per active board   /   Microseconds per move   /   Lower is faster",
)
for i, (label, c) in enumerate([("Median", mint), ("p95", gold), ("p99", "#90baff")]):
    rect(42 + i * 170, 166, 14, 14, c, 3)
    text(66 + i * 170, 180, label, 20, c, 700)
for i, r in enumerate(csv.DictReader((out / "capacity.csv").open())):
    y = 225 + i * 80
    text(40, y + 21, f'{int(r["games"]):,} games', 21, "#fff6df", 700)
    for j, key in enumerate(["p50_ns", "p95_ns", "p99_ns"]):
        v = float(r[key]) / 1000
        c = [mint, gold, "#90baff"][j]
        rect(229, y + 17 * j - 6, 22 * v, 9, c, 4)
        text(239 + 22 * v, y + 17 * j + 4, f"{v:.2f}", 16, c)
    text(1038, y + 21, f'{int(r["moves_s"]):,} moves/s', 20, muted, 600, "end")
finish("capacity")
