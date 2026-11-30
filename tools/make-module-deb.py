#!/usr/bin/env python3
"""Build a binary .deb for a module using tools/deb-packages.json."""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "tools" / "deb-packages.json"
MAINTAINER = "Cockpit Mountain Build <packages@cockpit-mountain.invalid>"


def read_version_source(project: Path, source: str) -> str | None:
    path = project / source
    if not path.is_file():
        return None
    if path.suffix == ".json":
        try:
            value = json.loads(path.read_text()).get("version")
        except (json.JSONDecodeError, OSError):
            return None
        return str(value) if value is not None else None
    value = path.read_text().strip()
    return value or None


def valid_debian_version(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    if value.startswith("v") and len(value) > 1 and value[1].isdigit():
        value = value[1:]
    result = subprocess.run(["dpkg", "--validate-version", value], capture_output=True, text=True)
    return value if result.returncode == 0 else None


def package_version(project: Path, metadata: dict[str, object]) -> str:
    for source in metadata.get("version_sources", []):
        candidate = valid_debian_version(read_version_source(project, str(source)))
        if candidate:
            return candidate

    describe = subprocess.run(
        ["git", "describe", "--tags", "--long", "--dirty=.dirty"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if describe.returncode == 0 and describe.stdout.strip():
        tag = describe.stdout.strip()
        tag = re.sub(r"^v(?=\d)", "", tag)
        tag = re.sub(r"-(\d+)-g([0-9a-f]+)$", r"+git\1.g\2", tag)
        candidate = valid_debian_version(tag)
        if candidate:
            return candidate

    short_sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    )
    suffix = short_sha.stdout.strip() if short_sha.returncode == 0 else "unknown"
    version = f"0+git{suffix}"
    dirty = subprocess.run(["git", "diff-index", "--quiet", "HEAD", "--"], cwd=ROOT)
    if dirty.returncode != 0:
        version += ".dirty"
    candidate = valid_debian_version(version)
    if not candidate:
        raise RuntimeError(f"Could not determine a Debian-valid version for {project}")
    return candidate


def ensure_within(root: Path, relative: str) -> Path:
    target = (root / relative).resolve()
    if target != root.resolve() and root.resolve() not in target.parents:
        raise RuntimeError(f"Package path escapes staging directory: {relative}")
    return target


def copy_payload(project: Path, stage: Path, item: dict[str, object]) -> None:
    pattern = str(item["source"])
    destination = str(item["destination"])
    matches = sorted(Path(path) for path in glob.glob(str(project / pattern), recursive=True))
    if not matches:
        if destination.startswith("usr/share/doc/"):
            return
        raise FileNotFoundError(f"Payload source not found: {project / pattern}")

    target_dir = ensure_within(stage, destination)
    for source in matches:
        if not source.exists() and not source.is_symlink():
            continue
        target = target_dir
        if not item.get("contents", False) and len(matches) == 1:
            if source.is_dir():
                target = ensure_within(stage, destination)
            else:
                target = ensure_within(stage, destination)
        if source.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            for child in source.iterdir():
                child_target = target / child.name
                if child.is_dir() and not child.is_symlink():
                    shutil.copytree(child, child_target, dirs_exist_ok=True, symlinks=True)
                elif child.is_symlink():
                    if child_target.exists() or child_target.is_symlink():
                        child_target.unlink()
                    child_target.symlink_to(os.readlink(child))
                else:
                    shutil.copy2(child, child_target, follow_symlinks=False)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target, follow_symlinks=False)


def control_text(metadata: dict[str, object], version: str) -> str:
    source_control = metadata.get("source_control")
    original: dict[str, str] = {}
    if source_control:
        for line in (ROOT / str(source_control)).read_text().splitlines():
            if not line.strip():
                break
            if line[:1].isspace():
                continue
            key, separator, value = line.partition(":")
            if separator:
                original[key] = value.strip()

    lines = [
        f"Package: {metadata['package']}",
        f"Version: {version}",
        f"Section: {metadata.get('section', original.get('Section', 'admin'))}",
        f"Priority: {metadata.get('priority', original.get('Priority', 'optional'))}",
        f"Architecture: {metadata.get('architecture', 'all')}",
        f"Maintainer: {metadata.get('maintainer', original.get('Maintainer', MAINTAINER))}",
        f"Depends: {', '.join(metadata.get('depends', [original.get('Depends', 'cockpit-bridge')]))}",
    ]
    for field, key in (("Suggests", "suggests"), ("Conflicts", "conflicts"), ("Replaces", "replaces")):
        values = metadata.get(key)
        if values is None and original.get(field):
            values = [value.strip() for value in original[field].split(",") if value.strip()]
        if values:
            lines.append(f"{field}: {', '.join(values)}")
    description = str(metadata.get("description", original.get("Description", "Cockpit extension package")))
    lines.append(f"Description: {description}")
    lines.extend(f" {line}" if line else " ." for line in str(metadata.get("long_description", "Cockpit extension package.")).splitlines())
    return "\n".join(lines) + "\n"


def debhelper_install_payload(project: Path, metadata: dict[str, object]) -> list[dict[str, object]] | None:
    install_file = metadata.get("install_file")
    if not install_file:
        return None
    path = project / str(install_file)
    if not path.is_file():
        raise FileNotFoundError(path)
    payload = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 2:
            raise RuntimeError(f"Expected source and destination in {path}: {line}")
        source, destination = fields
        destination = destination.rstrip("/")
        matches = glob.glob(str(project / source), recursive=True)
        if not matches:
            raise FileNotFoundError(f"Payload source not found: {project / source}")
        for match in matches:
            source_path = Path(match)
            if source_path.is_dir():
                payload.append({
                    "source": source_path.relative_to(project).as_posix(),
                    "destination": f"{destination}/{source_path.name}",
                    "contents": True,
                })
            else:
                payload.append({
                    "source": source_path.relative_to(project).as_posix(),
                    "destination": f"{destination}/{source_path.name}",
                })
    return payload


def build(metadata: dict[str, object], quick: bool) -> Path:
    project_rel = Path(str(metadata["project"]))
    project = (ROOT / project_rel).resolve()
    if ROOT.resolve() not in project.parents:
        raise RuntimeError(f"Project path is outside repository: {project_rel}")
    if not project.is_dir():
        raise FileNotFoundError(project)

    version = package_version(project, metadata)
    package = str(metadata["package"])
    architecture = str(metadata.get("architecture", "all"))
    output = project / f"{package}_{version}_{architecture}.deb"

    with tempfile.TemporaryDirectory(prefix=f"{package}.deb.", dir=os.environ.get("TMPDIR")) as temp:
        stage = Path(temp) / "root"
        debian = stage / "DEBIAN"
        debian.mkdir(parents=True)
        for entry in metadata.get("directories", []):
            directory = ensure_within(stage, str(entry["path"]))
            directory.mkdir(parents=True, exist_ok=True)
            directory.chmod(int(str(entry.get("mode", "0755")), 8))
        payload = debhelper_install_payload(project, metadata)
        if payload is None:
            payload = metadata.get("payload", [])
        for item in payload:
            copy_payload(project, stage, item)
        for target in metadata.get("version_files", []):
            path = ensure_within(stage, str(target))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(version + "\n")
            path.chmod(0o644)

        (debian / "control").write_text(control_text(metadata, version))
        command = ["dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(stage), str(output)]
        subprocess.run(command, check=True)

    if not output.is_file():
        raise RuntimeError(f"dpkg-deb did not create {output}")
    fields = subprocess.run(
        ["dpkg-deb", "-f", str(output), "Package", "Version", "Architecture"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip().replace("\n", " ")
    print(f"Built {output.relative_to(ROOT)} ({fields})")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", help="project path relative to repository root")
    parser.add_argument("--all", action="store_true", help="build every package in the module manifest")
    parser.add_argument("--exclude-project", action="append", default=[], help="skip a project path when using --all")
    parser.add_argument("--quick", action="store_true", help="skip package checks when supported")
    args = parser.parse_args()

    entries = json.loads(CONFIG.read_text())["packages"]
    if args.all:
        excluded = {value.rstrip("/") for value in args.exclude_project}
        selected = [entry for entry in entries if entry["project"] not in excluded]
    elif args.project:
        selected = [entry for entry in entries if entry["project"] == args.project.rstrip("/")]
        if not selected:
            print(f"No generic Debian package metadata for {args.project}", file=sys.stderr)
            return 2
    else:
        parser.error("pass --project or --all")

    try:
        for metadata in selected:
            build(metadata, args.quick)
    except (OSError, subprocess.CalledProcessError, RuntimeError, KeyError, ValueError) as error:
        print(f"make-module-deb: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
