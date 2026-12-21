"""Build reproducible Lambda ZIPs without contacting AWS."""

import argparse
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ARM = Path("target/aarch64-unknown-linux-musl/release")
ROOMS = Path("rooms")
DELIVERY = ["edge.py", "engine.py", "proof.py"]
REFEREE = [
    "engine.py",
    "proof.py",
    "owned.py",
    "sessions.py",
    "game.py",
    "hot.py",
    "limit.lua",
    "store.lua",
    "read.lua",
]


def write(z, name, data, executable=False):
    entry = ZipInfo(name)
    entry.create_system = 3
    entry.external_attr = (0o100755 if executable else 0o100644) << 16
    z.writestr(entry, data, compress_type=ZIP_DEFLATED)


def package(build, name):
    output = build / (name + ".zip")
    temp = output.with_suffix(".tmp")
    if name == "analytics":
        shutil.copyfile(build / "arrow.zip", temp)
    with ZipFile(temp, "a" if name == "analytics" else "w") as z:
        if name == "web":
            write(z, "bootstrap", (ARM / "senchess-rules-engine").read_bytes(), True)
        elif name == "analytics":
            if not {"numpy/__init__.py", "pyarrow/__init__.py"} <= set(z.namelist()):
                raise ValueError("Missing analytics dependencies")
            write(z, "lake.py", (ROOMS / "lake.py").read_bytes())
        else:
            for filename in REFEREE if name == "referee" else DELIVERY:
                write(z, filename, (ROOMS / filename).read_bytes())
            write(z, "referee", (ARM / "referee").read_bytes(), True)
            if name == "referee":
                lib = build / "redislib"
                if not (lib / "redis/__init__.py").is_file():
                    raise ValueError("Missing Redis client")
                for path in sorted((lib / "redis").rglob("*.py")):
                    write(z, path.relative_to(lib).as_posix(), path.read_bytes())
        if sum(item.file_size for item in z.infolist()) > 250 * 1024**2:
            raise ValueError("Uncompressed Lambda package exceeds 250 MiB")
    temp.replace(output)
    print(output.name, output.stat().st_size, "bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument(
        "packages", nargs="+", choices=["web", "delivery", "analytics", "referee"]
    )
    args = parser.parse_args()
    args.build.mkdir(parents=True, exist_ok=True)
    for package_name in args.packages:
        package(args.build, package_name)
