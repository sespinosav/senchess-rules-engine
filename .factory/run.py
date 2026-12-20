"""Portable project entry point. No model SDK or provider credentials."""
import argparse
import hashlib
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LOCAL = HERE / "local"
PY = LOCAL / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
SOURCES = json.loads((HERE / "sources.json").read_text())
GRAPH = SOURCES["graphify"]

# Choose by job and consequence, independent of the language of the request.
ROUTES = {
    "discovery": "interview-me", "idea": "idea-refine",
    "spec": "spec-driven-development", "criteria": "constraint-driven-development",
    "plan": "planning-and-task-breakdown", "build": "incremental-implementation",
    "context": "context-engineering", "research": "source-driven-development",
    "uncertain": "doubt-driven-development", "ui": "frontend-ui-engineering",
    "api": "api-and-interface-design", "test": "test-driven-development",
    "browser": "browser-testing-with-devtools", "bug": "debugging-and-error-recovery",
    "review": "code-review-and-quality", "simplify": "code-simplification",
    "security": "security-and-hardening", "performance": "performance-optimization",
    "accessibility": "accessibility-engineering", "git": "git-workflow-and-versioning",
    "ci": "ci-cd-and-automation", "migration": "deprecation-and-migration",
    "docs": "documentation-and-adrs", "observe": "observability-and-instrumentation",
    "release": "shipping-and-launch", "guide": "using-agent-skills",
}
IMPACT = {"api", "bug", "migration", "security", "simplify", "review", "release", "audit"}
SIMPLIFY = {"build", "ui", "api", "bug", "migration", "simplify", "performance"}
PONY = {"review": "ponytail-review", "audit": "ponytail-audit", "debt": "ponytail-debt"}


DESIGN = "factory-design-intelligence"
VISUAL = {"ui", "design", "critique", "interaction", "accessibility"}


def plan(jobs, shared=False):
    visual = bool(VISUAL.intersection(jobs))
    selected = [DESIGN] if visual else []
    for job in jobs:
        if job in ROUTES:
            selected.append("agent-skills/" + ROUTES[job])
        if job in PONY:
            selected.append("ponytail/" + PONY[job])
    if SIMPLIFY.intersection(jobs) and not PONY.keys() & set(jobs):
        selected.append("ponytail/ponytail")
    files = [f".factory/library/{name}/SKILL.md" for name in dict.fromkeys(selected)]
    result = {
        "phases": jobs,
        "git_policy": "Conventional Commits for new commit subjects and PR titles. Check with .factory/conventional.py --title TITLE.",
        "read": files,
        "impact_required": bool(shared or IMPACT.intersection(jobs)),
        "graph_command": "python3 .factory/run.py impact <symbol>",
        "verification": "Replay the intended outcome and a failure. Record evidence and gaps.",
    }
    if visual:
        reviewing = bool({"critique", "review"}.intersection(jobs))
        mode = "explore" if "design" in jobs else "evolve"
        result["design"] = {
            "mode": "critique" if reviewing else mode,
            "record": ("Inspect neutral candidates before reading the builder's rationale."
                       if reviewing else "Read DESIGN.md or the existing system. Preserve local decisions."),
            "handoff": ("Complete the review packet and run design check. Disclose missing observations."
                        if reviewing else "Inspect rendered states and run plan critique. Report missing evidence."),
        }
    return result


def records_dir():
    folder = ROOT / ".factory-records"
    log = folder / "usage.jsonl"
    if folder.is_symlink() or log.is_symlink():
        raise SystemExit("Unsafe record path")
    if not folder.exists():
        folder.mkdir(mode=0o700)
        (folder / ".gitignore").write_text("*\n")
    if (folder / ".gitignore").is_symlink() or not (folder / ".gitignore").is_file() or (folder / ".gitignore").read_bytes() != b"*\n":
        raise SystemExit("Expected an ignored .factory-records directory")
    return folder


def record(action, data):
    log = records_dir() / "usage.jsonl"
    entry = {"time": datetime.now(timezone.utc).isoformat(), "action": action, **data}
    with log.open("a", encoding="utf-8") as out:
        out.write(json.dumps(entry) + "\n")


def verify():
    expected = json.loads((HERE / "manifest.json").read_text())
    for name, digest in expected.items():
        path = HERE / name
        if (not path.is_file() or path.is_symlink() or HERE not in path.resolve().parents
                or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise SystemExit(f"Changed or missing Factory file: {name}")
    for package, names in [("agent-skills", ROUTES.values()), ("ponytail", SOURCES["ponytail"]["skills"])]:
        present = {p.parent.name for p in (HERE / "library" / package).glob("*/SKILL.md")}
        if present != set(names) or len(present) != SOURCES[package].get("count", len(names)):
            raise SystemExit(f"Catalog mismatch in {package}")
    if not (HERE / "library" / DESIGN / "SKILL.md").is_file():
        raise SystemExit("Design skill unavailable")
    if LOCAL.is_symlink() or (LOCAL / "env").is_symlink():
        raise SystemExit("Unsafe runtime path")


def setup():
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Run setup with Python 3.12 for the pinned wheel set.")
    LOCAL.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-I", "-m", "venv", str(LOCAL / "env")], check=True)
    subprocess.run([str(PY), "-I", "-m", "pip", "--isolated", "--disable-pip-version-check",
                    "install", "-q", "--require-hashes", "--only-binary=:all:",
                    "-r", str(HERE / GRAPH["lock"])], check=True)


def doctor():
    if not PY.is_file():
        raise SystemExit("Graphify environment missing. Run python3.12 .factory/run.py setup")
    check = ("from importlib.metadata import version;import graphify,tree_sitter;"
             "print(version('graphifyy'))")
    actual = subprocess.check_output([str(PY), "-I", "-c", check], text=True).strip()
    if actual != GRAPH["version"]:
        raise SystemExit("Unexpected Graphify version")
    subprocess.run([str(PY), "-I", "-m", "pip", "--isolated", "--disable-pip-version-check",
                    "check"], check=True)
    print(f"Factory {SOURCES['version']} | Graphify {actual} | 26 Agent Skills | 4 Ponytail workflows | Factory Design Intelligence")


def impact(symbol):
    if not symbol.strip() or symbol.startswith("-"):
        raise SystemExit("Provide a source symbol or search phrase.")
    if not PY.is_file():
        raise SystemExit("Run python3.12 .factory/run.py setup")
    # Copy only regular Git-visible source files. Never follow a project symlink.
    paths = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others",
                                     "--exclude-standard", "--", "."], cwd=ROOT)
    extensions = set("py js mjs cjs jsx ts tsx java go rs rb cs c h cpp hpp cc php swift kt "
                     "kts scala lua zig bash sh ex exs ml mli ps1 jl groovy vue svelte".split())
    with tempfile.TemporaryDirectory(dir=LOCAL) as tmp:
        base = Path(tmp)
        src = base / "src"
        src.mkdir()
        count = 0
        for item in paths.split(b"\0"):
            name = Path(os.fsdecode(item))
            if (not name.parts or name.is_absolute() or ".." in name.parts
                    or any(p.startswith(".") or p in {"node_modules", "vendor", "dist", "build"}
                           for p in name.parts) or name.suffix[1:].lower() not in extensions):
                continue
            file = ROOT / name
            if not file.is_file() or file.resolve() != file:
                continue
            copy = src / name
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(file.read_bytes())
            count += 1
        if not count:
            raise SystemExit("No eligible source files. Inspect manually and record the coverage gap.")
        out = base / "graph"
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "LANG", "TMPDIR") if k in os.environ}
        env.update(HOME=str(base), USERPROFILE=str(base), GRAPHIFY_OUT=str(out))
        command = [str(PY), "-I", "-m", "graphify"]
        subprocess.run(command + ["extract", ".", "--code-only"], env=env, cwd=src, check=True)
        graph = out / "graph.json"
        if not graph.is_file() or not json.loads(graph.read_bytes()).get("nodes"):
            raise SystemExit("No graph produced. Inspect source directly.")
        subprocess.run(command + ["query", symbol, "--graph", str(graph)], env=env, cwd=src, check=True)
        record("graph-query", {"source_files_considered": count, "version": GRAPH["version"]})
        print("Check actual callers and dynamic boundaries before relying on these results.")


def main():
    if sys.argv[1:2] == ["design"]:
        verify()
        if sys.argv[2:3] == ["capture"] and "--help" not in sys.argv:
            records_dir()
        script = HERE / "library" / DESIGN / "scripts" / "design.py"
        raise SystemExit(subprocess.call([sys.executable, "-I", "-B", str(script), *sys.argv[2:]], cwd=ROOT))
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in ("setup", "doctor"):
        commands.add_parser(name)
    commands.add_parser("design", help="Design record, browser capture, comparison and review")
    route = commands.add_parser("plan")
    route.add_argument("jobs", nargs="+", choices=sorted(ROUTES.keys() | PONY.keys() | VISUAL))
    route.add_argument("--shared", action="store_true")
    route.add_argument("--skill", action="append", default=[], help="Select a matching local specialist")
    spec = commands.add_parser("specialize", help="Import a reviewed project skill from a local Git clone")
    spec.add_argument("clone", type=Path)
    spec.add_argument("directory", help="Relative skill directory at the reviewed commit")
    spec.add_argument("--commit", required=True)
    spec.add_argument("--when", required=True, help="Specific module, task and applicability limits")
    spec.add_argument("--phases", nargs="+", required=True, choices=sorted(ROUTES.keys() | PONY.keys() | VISUAL))
    spec.add_argument("--apply", action="store_true")
    commands.add_parser("impact").add_argument("symbol")
    note = commands.add_parser("record")
    note.add_argument("tool", choices=["ponytail", "agent-skills", "graphify", DESIGN, "project-skill"])
    note.add_argument("outcome", help="Sanitized finding and evidence reference")
    args = cli.parse_args()
    verify()
    specialists = runpy.run_path(str(HERE / "specialists.py"))
    if args.command == "specialize":
        specialists["install"](args)
    elif args.command == "plan":
        recommendation = plan(args.jobs, args.shared)
        specialists["route"](recommendation, args.skill)
        print(json.dumps(recommendation, indent=2))
        record("recommendation", recommendation)
    elif args.command == "impact":
        impact(args.symbol)
    elif args.command == "record":
        record("self-report", {"tool": args.tool, "outcome": args.outcome})
    else:
        if args.command == "setup":
            setup()
        doctor()
        if args.command == "doctor":
            print("Project skills:", ", ".join(specialists["catalog"]()) or "none")


if __name__ == "__main__":
    main()
