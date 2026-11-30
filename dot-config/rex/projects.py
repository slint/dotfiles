"""Read the existing tms catalogue for Rex."""
import json
from pathlib import Path

import tomllib


def catalogue(config):
    projects = {}
    excluded = config.get("excluded_dirs", [])
    for root in config.get("search_dirs", []):
        pending = [(Path(root["path"]).expanduser(), root.get("depth", 10))]
        visited = set()
        while pending:
            path, depth = pending.pop()
            if any(part in str(path) for part in excluded):
                continue
            if not path.is_dir():
                continue
            resolved = str(path.resolve())
            if resolved in visited:
                continue
            visited.add(resolved)
            if (path / ".git").exists() or (
                (path / "HEAD").is_file() and (path / "objects").is_dir()
            ):
                projects[resolved] = {"path": resolved, "name": path.name, "kind": "git"}
            elif depth > 0:
                try:
                    pending.extend((p, depth - 1) for p in path.iterdir() if p.is_dir())
                except PermissionError:
                    continue
    for bookmark in config.get("bookmarks", []):
        path = Path(bookmark["path"]).expanduser()
        if path.is_dir():
            resolved = str(path.resolve())
            projects[resolved] = {
                "path": resolved,
                "name": bookmark.get("name", path.name),
                "kind": "bookmark",
            }
    return sorted(projects.values(), key=lambda p: (p["name"].casefold(), p["path"]))


def main():
    path = Path.home() / "Library/Application Support/tms/config.toml"
    with path.open("rb") as stream:
        config = tomllib.load(stream)
    print(json.dumps(catalogue(config)))


if __name__ == "__main__":
    main()
