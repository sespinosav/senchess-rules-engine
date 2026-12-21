"""Run both README snippets as a clean downstream Cargo project."""

from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
readme = (root / "README.md").read_text()
section = readme.split("## Use the Rust library without AWS", 1)[1].split("\n## ", 1)[0]


def snippet(lang):
    return re.search(r"```" + lang + r"\n(.*?)```", section, re.S)[1]


with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp)
    (project / "src").mkdir()
    (project / "Cargo.toml").write_text(
        '[package]\nname = "local-board"\nversion = "0.1.0"\nedition = "2024"\n'
        + snippet("toml")
    )
    (project / "src/main.rs").write_text(snippet("rust"))
    subprocess.run(["cargo", "run", "--quiet"], cwd=project, check=True)
    tree = subprocess.check_output(
        ["cargo", "tree", "--locked", "--offline", "--prefix", "none"],
        text=True,
        cwd=project,
    )
    crates = {line.split()[0] for line in tree.splitlines()}
    assert "senchess-rules-engine" in crates
    assert not crates.intersection({"lambda_runtime", "tokio", "fips204", "base64"})
    subprocess.run(["cargo", "run", "--offline", "--locked"], cwd=project, check=True)
    print("Standalone consumer passed without gateway dependencies.")
