#!/usr/bin/env python3
"""List built Debian artifacts in build/debs/manifest.tsv."""

from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SEARCH_ROOTS = (ROOT / "cockpit", ROOT / "plugins", ROOT / "examples")
OUTPUT = ROOT / "build" / "debs" / "manifest.tsv"


def find_packages() -> list[Path]:
    # Cockpit core's multi-binary build writes its .debs at the repository root.
    found: list[Path] = list(ROOT.glob("*.deb"))
    for search_root in SEARCH_ROOTS:
        for path in search_root.rglob("*.deb"):
            relative_parts = path.relative_to(ROOT).parts
            if any(part in {"node_modules", ".git", "tmp", "build"} for part in relative_parts):
                continue
            if path.is_file():
                found.append(path)
    return sorted(found)


def main() -> int:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    rows = ["Package\tVersion\tArchitecture\tPath"]
    for path in find_packages():
        result = subprocess.run(
            ["dpkg-deb", "-f", str(path), "Package", "Version", "Architecture"],
            check=True,
            capture_output=True,
            text=True,
        )
        fields = [line.partition(":")[2].strip() for line in result.stdout.strip().splitlines()]
        if len(fields) != 3:
            raise RuntimeError(f"Unexpected package metadata from {path}")
        relative = path.relative_to(ROOT).as_posix()
        rows.append("\t".join((*fields, relative)))
    OUTPUT.write_text("\n".join(rows) + "\n")
    print(f"Wrote {len(rows) - 1} package paths to {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
