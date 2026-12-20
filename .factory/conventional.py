"""Validate commit headers and pull request titles without executing their contents."""
import argparse
import json
import re
import subprocess
from pathlib import Path

HEADER = re.compile(
    r"(?:build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)"
    r"(?:\([a-z0-9][a-z0-9._/-]*\))?!?: [^\s\x00-\x1f][^\r\n\x00-\x1f]*"
)


def valid(title):
    return isinstance(title, str) and title == title.strip() and bool(HEADER.fullmatch(title))


def targets(event):
    pr = event.get("pull_request")
    if pr is not None:
        title, start, end = pr["title"], pr["base"]["sha"], pr["head"]["sha"]
    else:
        title, start, end = None, event["before"], event["after"]
    if not all(re.fullmatch("[0-9a-f]{40}", oid) for oid in (start, end)):
        raise ValueError("Expected full GitHub commit IDs")
    return title, start + ".." + end if int(start, 16) else end


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--title")
    source.add_argument("--event", type=Path)
    source.add_argument("--message-file", type=Path)
    args = cli.parse_args()
    if args.event:
        title, span = targets(json.loads(args.event.read_text(encoding="utf8")))
    elif args.message_file:
        title, span = args.message_file.read_text(encoding="utf8").partition("\n")[0], None
    else:
        title, span = args.title, None
    errors = []
    if title is not None and not valid(title):
        errors.append("title")
    if span:
        commits = subprocess.check_output(
            ["git", "log", "--format=%H%x00%B%x00", span, "--"]
        ).decode("utf8", "replace").split("\0")
        for sha, message in zip(commits[::2], commits[1::2]):
            if not valid(message.partition("\n")[0]):
                errors.append(sha.strip()[:12])
    if errors:
        raise SystemExit("Expected type(scope): description or type: description in " + ", ".join(errors))


if __name__ == "__main__":
    main()
