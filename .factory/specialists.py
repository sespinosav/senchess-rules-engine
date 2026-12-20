"""Import one reviewed Git subtree. Never invoke its installer or scripts."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent.parent / ".factory-skills"


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def digest(files):
    return {name: hashlib.sha256(value).hexdigest() for name, value in sorted(files.items())}


def install(args):
    def git(*cmd):
        return subprocess.check_output(["git", "-C", str(args.clone.resolve()), *cmd])

    require(re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", args.commit), "Use a full reviewed commit ID")
    require(git("rev-parse", "HEAD").decode().strip() == args.commit, "Source revision changed")
    origin = git("remote", "get-url", "origin").decode().strip()
    require(re.fullmatch(r"https://[A-Za-z0-9.-]+/[\w./-]+", origin), "Use a clean HTTPS repository URL")
    require(args.when.strip(), "Supply a concrete activation condition")
    sub = args.directory
    require(sub == "." or all(re.fullmatch(r"[\w-][\w.-]*", part) for part in sub.split("/")),
            "Specify one relative directory")
    tree = args.commit if sub == "." else f"{args.commit}:{sub}"
    files = {}
    notices = re.compile(r"(license|licence|notice|copying)(\.(md|txt))?", re.I)
    for ref, root in [(tree, False), (args.commit, True)]:
        for row in git("ls-tree", "-z" if root else "-rz", ref).split(b"\0"):
            if not row:
                continue
            meta, raw = row.split(b"\t", 1)
            mode, kind, oid = meta.decode().split()
            path = raw.decode()
            if root and not notices.fullmatch(path):
                continue
            require(kind == "blob" and mode in {"100644", "100755"} and
                    all(re.fullmatch(r"[\w-][\w. -]*", part) for part in path.split("/")),
                    f"Unsupported file or link: {path}")
            key = "upstream/" + path if root else "skill/" + path
            files[key] = git("cat-file", "blob", oid)
    require("skill/SKILL.md" in files, "Select a directory containing SKILL.md")
    require(any(notices.fullmatch(Path(k).name) and not Path(k).name.lower().startswith("notice")
                for k in files), "Missing license. Review upstream terms before adding this skill.")
    header = files["skill/SKILL.md"].decode().splitlines()
    require(header and header[0] == "---" and "---" in header[1:], "Missing skill metadata")
    name = next((line[5:].strip().strip("\"'") for line in header[1:header.index("---", 1)]
                 if line.startswith("name:")), "")
    require(re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name), "Invalid skill name")
    meta = dict(name=name, source=origin, commit=args.commit, directory=sub, when=args.when,
                phases=sorted(set(args.phases)), files=digest(files))
    print(json.dumps(meta, indent=2))
    dest = BASE / name
    require(not BASE.is_symlink() and not dest.is_symlink(), "Refusing linked skill path")
    require(not dest.exists(), "Already present. Preserve local changes and review any upgrade.")
    if not args.apply:
        print("Preview only. Review the pinned files before using --apply.")
        return
    BASE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE) as stage:
        folder = Path(stage) / name
        for key, content in files.items():
            file = folder / key
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as out:
                out.write(content)
        (folder / "source.json").write_text(json.dumps(meta, indent=2) + "\n")
        (folder / ".gitattributes").write_text("* -text\n")
        folder.rename(dest)
    print(f"Installed .factory-skills/{name}")


def catalog():
    require(not BASE.is_symlink(), "Refusing linked skills directory")
    result = {}
    for lock in sorted(BASE.glob("*/source.json")):
        folder = lock.parent
        require(not folder.is_symlink() and not lock.is_symlink(), "Linked project skill")
        try:
            meta = json.loads(lock.read_bytes())
            require(meta["name"] == folder.name and isinstance(meta["when"], str)
                    and isinstance(meta["phases"], list), f"Invalid metadata: {lock}")
            files = {}
            for path in folder.rglob("*"):
                require(not path.is_symlink(), f"Linked file: {path}")
                if path.is_file() and path not in (lock, folder / ".gitattributes"):
                    files[path.relative_to(folder).as_posix()] = path.read_bytes()
            require("skill/SKILL.md" in files and digest(files) == meta["files"],
                    f"Project skill changed: {folder.name}. Review before use.")
            result[folder.name] = meta
        except (ValueError, KeyError, TypeError, OSError):
            raise SystemExit(f"Invalid project skill: {lock}") from None
    return result


def route(result, selected):
    candidates = {name: item["when"] for name, item in catalog().items()
                  if set(result["phases"]).intersection(item["phases"])}
    if candidates:
        result["project_candidates"] = candidates
    for name in dict.fromkeys(selected):
        require(name in candidates, f"No matching project skill for this phase: {name}")
        result["read"].append(f".factory-skills/{name}/skill/SKILL.md")
