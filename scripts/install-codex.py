#!/usr/bin/env python3
"""Install the Codex roles and skills for one project or for your user account."""

import argparse
import os
from pathlib import Path


def asset_paths(repo_root: Path) -> list[Path]:
    files = list((repo_root / ".codex/agents").glob("*.toml"))
    for directory, subdirectories, names in os.walk(
        repo_root / ".agents/skills", followlinks=True
    ):
        if "__pycache__" in subdirectories:
            subdirectories.remove("__pycache__")
        files.extend(Path(directory) / name for name in names if name != ".DS_Store")
    return sorted(path.relative_to(repo_root) for path in files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("target", nargs="?", type=Path, help="Existing target project directory")
    scope.add_argument(
        "--global", dest="user_install", action="store_true",
        help="Install agents in ~/.codex/agents and skills in ~/.agents/skills",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    target = Path.home() if args.user_install else args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error(f"target directory does not exist: {target}")
    if target == repo_root:
        print("Codex roles and skills are already available in this checkout.")
        return

    additions = []
    conflicts = set()
    for relative in asset_paths(repo_root):
        destination = target / relative
        for parent in reversed(relative.parents[:-1]):
            directory = target / parent
            if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
                conflicts.add(parent)
                break
        else:
            content = (repo_root / relative).read_bytes()
            if destination.is_symlink() or (
                destination.exists()
                and (not destination.is_file() or destination.read_bytes() != content)
            ):
                conflicts.add(relative)
            elif not destination.exists():
                additions.append((destination, content))

    if conflicts:
        parser.exit(1, "Existing paths conflict with the Codex bundle:\n" + "".join(
            f"  {path}\n" for path in sorted(conflicts)
        ))

    for destination, content in additions:
        if not args.dry_run:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as output:
                output.write(content)
        action = "Would add" if args.dry_run else "Added"
        print(f"{action} {destination.relative_to(target)}")
    if not additions:
        print("Codex roles and skills are already installed.")


if __name__ == "__main__":
    main()
