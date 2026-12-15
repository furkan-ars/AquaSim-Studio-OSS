"""Keep source and macOS package versions aligned without importing Qt."""
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def check():
    version = r"(\d+\.\d+\.\d+)"
    patterns = {
        "main.py": rf"""^VERSION\s*=\s*['"]{version}['"]\s*$""",
        "AquaSim Studio.spec": rf"""^version\s*=\s*['"]{version}['"]\s*$""",
        "build.command": rf"""^release="dist/{version}"\s*$""",
        "README.md": rf"^\*\*Source version {version}\*\*",
        "README.tr.md": rf"^# AquaSim Studio {version}\s*$",
    }
    versions = {}
    for name, pattern in patterns.items():
        matches = re.findall(pattern, (ROOT / name).read_text(encoding="utf-8"), re.M)
        if len(matches) != 1:
            raise SystemExit(f"Expected one version in {name}")
        versions[name] = matches[0]
    if len(set(versions.values())) != 1:
        raise SystemExit(f"Inconsistent versions {versions}")
    tag = "v" + versions["main.py"]
    if os.getenv("GITHUB_REF_TYPE") == "tag" and os.getenv("GITHUB_REF_NAME") != tag:
        raise SystemExit(f"Expected tag {tag}")
    print(f"Source and packaging match {tag}")


if __name__ == "__main__":
    check()
