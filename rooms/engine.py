"""Line-oriented local bridge to the independent Rust referee."""

import json, os, subprocess

proc = None


def rust(request):
    global proc
    if proc is None or proc.poll() is not None:
        proc = subprocess.Popen(
            [os.getenv("REFEREE", "./referee")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
    proc.stdin.write(json.dumps(request, separators=(",", ":")) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())
