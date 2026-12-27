#!/usr/bin/env python3
"""Install the Codex roles and skills for one project or for your user account."""

import argparse
import os
from pathlib import Path
from shutil import copymode
from tempfile import NamedTemporaryFile


def asset_paths(repo_root: Path) -> list[Path]:
    files = list((repo_root / ".codex/agents").glob("*.toml"))
    for directory, subdirectories, names in os.walk(
        repo_root / ".agents/skills", followlinks=True
    ):
        if "__pycache__" in subdirectories:
            subdirectories.remove("__pycache__")
        files.extend(Path(directory) / name for name in names if name != ".DS_Store")
    return sorted(path.relative_to(repo_root) for path in files)


def update_file(destination: Path, content: bytes) -> None:
    """Replace an installed file after the new contents have been written."""
    with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(content)
            output.close()
            copymode(destination, temporary)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("target", nargs="?", type=Path, help="Existing target project directory")
    scope.add_argument(
        "--global", dest="user_install", action="store_true",
        help="Install agents in ~/.codex/agents and skills in ~/.agents/skills",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing")
    parser.add_argument(
        "--force", action="store_true",
        help="Reinstall bundle files even when their contents are identical",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    target = Path.home() if args.user_install else args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error(f"target directory does not exist: {target}")
    if target == repo_root:
        print("Codex roles and skills are already available in this checkout.")
        return

    changes = []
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
            if destination.is_symlink() or (destination.exists() and not destination.is_file()):
                conflicts.add(relative)
            elif not destination.exists():
                changes.append((destination, content, False))
            elif args.force or destination.read_bytes() != content:
                changes.append((destination, content, True))

    if conflicts:
        parser.exit(1, "Existing paths conflict with the Codex bundle:\n" + "".join(
            f"  {path}\n" for path in sorted(conflicts)
        ))

    for destination, content, update in changes:
        if not args.dry_run:
            if update:
                update_file(destination, content)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with destination.open("xb") as output:
                    output.write(content)
        if update:
            action = "Would update" if args.dry_run else "Updated"
        else:
            action = "Would add" if args.dry_run else "Added"
        print(f"{action} {destination.relative_to(target)}")
    if not changes:
        print("Codex roles and skills are already installed.")


if __name__ == "__main__":
    main()
