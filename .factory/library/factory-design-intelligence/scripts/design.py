"""Local design record, browser evidence and review checks."""
import argparse
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

SKILL = Path(__file__).resolve().parents[1]
VIEWS = [(390, 844), (1366, 700), (1876, 951)]
WEIGHTS = {"identity": 20, "usability": 20, "composition": 15, "typography": 10,
           "coherence": 10, "iconography": 10, "motion": 5, "responsive": 5,
           "accessibility": 5}
OBSERVATIONS = ("first_impression", "brand_swap", "task_and_result", "keyboard",
                "narrow_layout", "recovery", "assistive_technology", "remaining_risks")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    return (isinstance(value, str) and len(value.strip()) >= 2
            and value.strip().lower() not in {"unknown", "todo", "tbd", "pending", "n/a", "not run", "skipped", "unverified"})


def load(folder):
    path = folder / "capture.json"
    require(not path.is_symlink(), "Linked capture")
    raw = path.read_bytes()
    data = json.loads(raw)
    views = data["views"]
    require([(v["width"], v["height"]) for v in views] == VIEWS, "Incomplete viewports")
    for v in views:
        image = folder / f"{v['width']}.png"
        require(not image.is_symlink(), "Linked image")
        png = image.read_bytes()
        require(png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) > 24
                and struct.unpack(">II", png[16:24]) == (v["width"], v["height"])
                and hashlib.sha256(png).hexdigest() == v["sha256"], f"Invalid evidence at {image}")
        require(all(type(v[k]) is int and v[k] >= 0 for k in ("overflow", "broken", "errors")),
                "Missing layout checks")
        require(isinstance(v["blocks"], list) and all(isinstance(b, str) for b in v["blocks"]),
                "Invalid layout signature")
    return data, hashlib.sha256(raw).hexdigest()


def capture(args):
    require(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", args.name), "Use a short capture name")
    require(text(args.builder) and text(args.build), "Identify the builder and build")
    base = Path(".factory-records/design")
    require(not base.is_symlink(), "Linked evidence directory")
    base.mkdir(exist_ok=True)
    folder = base / args.name
    require(not folder.exists() and not folder.is_symlink(), "Use a fresh capture name")
    node = shutil.which("node")
    require(node, "Node and project Playwright are required for automated capture")
    with tempfile.TemporaryDirectory(dir=base) as temp:
        subprocess.run([node, str(SKILL / "scripts/capture.mjs"), args.url, temp,
                        args.ready, args.channel], check=True, timeout=180)
        manifest = Path(temp) / "capture.json"
        data = json.loads(manifest.read_bytes())
        data.update(build=args.build, builder=args.builder)
        manifest.write_text(json.dumps(data, indent=2) + "\n")
        data, digest = load(Path(temp))
        views = data["views"]
        packet = {"build": args.build, "builder": args.builder, "capture_sha256": digest,
                  "reviewer": "", "independent": None, "critical_issues": None,
                  "required_checks_performed": None,
                  "observations": dict.fromkeys(OBSERVATIONS, ""),
                  "scores": {key: {"rating": None, "evidence": ""} for key in WEIGHTS}}
        (Path(temp) / "review.json").write_text(json.dumps(packet, indent=2) + "\n")
        folder.mkdir()
        for file in Path(temp).iterdir():
            file.rename(folder / file.name)
    print(folder)
    print(json.dumps([{k: v[k] for k in ("width", "overflow", "broken", "errors")} for v in views]))


def compare(left, right):
    a, _ = load(left)
    b, _ = load(right)
    for x, y in zip(a["views"], b["views"]):
        ratio = None
        if min(len(x["blocks"]), len(y["blocks"])) >= 3:
            ratio = round(SequenceMatcher(None, x["blocks"], y["blocks"], autojunk=False).ratio(), 3)
        print(json.dumps({"width": x["width"], "same_pixels_file": x["sha256"] == y["sha256"],
                          "geometry_overlap": ratio}))
    print("Inspect the screenshots. Geometry alone cannot establish originality.")


def check(folder, build):
    data, digest = load(folder)
    views = data["views"]
    review = json.loads((folder / "review.json").read_bytes())
    require(text(build) and review["build"] == build == data["build"]
            and review["builder"] == data["builder"] and review["capture_sha256"] == digest,
            "Review belongs to a different build or capture")
    for v in views:
        require(not (v["overflow"] or v["errors"] or v["broken"]),
                f"Inspect overflow, page errors or broken images at {v['width']}px")
    require(review["critical_issues"] == [], "Resolve critical findings or confirm none were observed")
    require(review["independent"] is True and text(review["reviewer"]) and text(review["builder"])
            and review["builder"].strip().casefold() != review["reviewer"].strip().casefold(),
            "A separate reviewer must attest to independent inspection")
    require(review["required_checks_performed"] is True, "Required inspection is incomplete")
    for key in OBSERVATIONS:
        require(text(review["observations"][key]), f"Missing observation: {key}")
    total = 0
    for key, weight in WEIGHTS.items():
        item = review["scores"][key]
        rating = item["rating"]
        require(type(rating) is int and 1 <= rating <= 5 and text(item["evidence"]),
                f"Supply a rating from 1 to 5 and observed evidence for {key}")
        minimum = 4 if key in ("identity", "usability", "accessibility", "responsive") else 3
        require(rating >= minimum, f"Revise {key} before handoff")
        total += rating * weight
    require(total >= 400, f"Weighted score {total / 5:g}/100 is below 80")
    print(f"Review record complete at {total / 5:g}/100. Reviewer identity and claims are self-reported.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("init", help="Create DESIGN.md if absent")
    cap = modes.add_parser("capture", help="Capture a trusted loopback preview")
    cap.add_argument("name")
    cap.add_argument("url")
    cap.add_argument("--build", required=True)
    cap.add_argument("--builder", required=True)
    cap.add_argument("--ready", required=True, help="Selector for the loaded state")
    cap.add_argument("--channel", choices=["chrome", "msedge"], default="")
    comp = modes.add_parser("compare", help="Compare two capture folders")
    comp.add_argument("left", type=Path)
    comp.add_argument("right", type=Path)
    gate = modes.add_parser("check", help="Validate a completed review packet")
    gate.add_argument("folder", type=Path)
    gate.add_argument("--build", required=True)
    args = parser.parse_args()
    try:
        if args.mode == "init":
            with Path("DESIGN.md").open("xb") as out:
                out.write((SKILL / "design-systems/template.md").read_bytes())
            print("Created DESIGN.md. Complete it with actual project decisions.")
        elif args.mode == "capture":
            capture(args)
        elif args.mode == "compare":
            compare(args.left, args.right)
        else:
            check(args.folder, args.build)
    except subprocess.SubprocessError:
        raise SystemExit("Browser capture stopped. Check the local preview and browser setup.") from None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(f"Design check stopped: {error}") from None


if __name__ == "__main__":
    main()
