"""Scan a project tree for export hygiene.

A public checkout has a real .git directory. NUL bytes there are normal.
A NUL byte in a project file is still a failure.
"""

from pathlib import Path
from typing import Optional


def tree_problem(root: Path) -> Optional[str]:
    return _scan(root, root)


def _scan(root: Path, directory: Path) -> Optional[str]:
    children = sorted(directory.iterdir(), key=lambda item: item.name)
    for path in children:
        if path.name == ".git":
            continue
        relative = path.relative_to(root).as_posix()
        if path.is_symlink() or path.name == "__pycache__":
            return "invalid tree entry: " + relative
        if path.is_dir():
            problem = _scan(root, path)
            if problem:
                return problem
            continue
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            return "NUL byte: " + relative
        try:
            data.decode("utf-8")
        except UnicodeError:
            return "not UTF-8: " + relative
    return None
