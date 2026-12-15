"""Print a reproducible manifest hash for an external experiment directory.

The manifest covers regular files only, with paths relative to the directory
and POSIX separators.  Python bytecode caches are excluded by default because
importing the experiment scripts regenerates them and would silently change the
hash; use ``--include-cache`` only when auditing the raw directory state.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

CACHE_DIR_NAMES = {"__pycache__"}
CACHE_SUFFIXES = {".pyc", ".pyo"}


def _iter_files(root: Path, include_cache: bool) -> Iterator[tuple[Path, str]]:
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if not include_cache and (
            CACHE_DIR_NAMES.intersection(relative.parts)
            or path.suffix in CACHE_SUFFIXES
        ):
            continue
        yield path, relative.as_posix()


def manifest_hash(root: Path, *, include_cache: bool = False) -> tuple[int, str]:
    rows = [
        {"path": relative, "sha256": sha256(path.read_bytes()).hexdigest()}
        for path, relative in _iter_files(root, include_cache)
    ]
    rows.sort(key=lambda row: row["path"].encode("utf-8"))
    text = "".join(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
        for row in rows
    )
    return len(rows), sha256(text.encode("utf-8")).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="experiment directory to hash")
    parser.add_argument(
        "--include-cache",
        action="store_true",
        help="also hash __pycache__ and *.pyc files (not a stable baseline)",
    )
    options = parser.parse_args()
    count, digest = manifest_hash(options.directory, include_cache=options.include_cache)
    print(json.dumps({
        "directory": str(options.directory),
        "files": count,
        "manifest_sha256": digest,
        "includes_cache": options.include_cache,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
