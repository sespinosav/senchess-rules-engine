"""Check parity and collect small sequential samples, without stress testing."""

import json, os, time, statistics
import requests
from websockets.sync.client import connect

url = os.environ["ENGINE_URL"]
request = {"protocol": 1, "moves": ["e2e4", "e7e5"], "uci": "g1f3"}
with requests.Session() as client, connect(os.environ["ENGINE_WS"]) as ws:
    for kind in ("HTTPS", "WSS"):
        samples = []
        for _ in range(31):
            start = time.perf_counter_ns()
            if kind == "HTTPS":
                r = client.post(url + "/v1/play", json=request, timeout=10)
                r.raise_for_status()
                result = r.json()
            else:
                ws.send(json.dumps(request))
                result = json.loads(ws.recv(timeout=10))
            elapsed = time.perf_counter_ns() - start
            assert result["san"] == ["e4", "e5", "Nf3"] and result["version"] == 3
            samples.append(
                (result["engineNs"] / 1000, result["totalNs"] / 1000, elapsed / 1e6)
            )
        print(kind, "first", samples[0])
        for key, values in zip(
            ["move µs", "rules µs", "round trip ms"], zip(*samples[1:])
        ):
            print(
                key,
                "median",
                round(statistics.median(values), 3),
                "p95",
                round(sorted(values)[28], 3),
            )
    bad = {"protocol": 1, "uci": "e2e5"}
    ws.send(json.dumps(bad))
    error = client.post(url + "/v1/play", json=bad, timeout=10)
    assert error.status_code == 422 and error.json() == json.loads(
        ws.recv(timeout=10)
    ) == {"code": "ILLEGAL_MOVE", "ply": 1}
