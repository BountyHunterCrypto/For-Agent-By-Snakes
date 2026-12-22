#!/usr/bin/env python3
"""Archive manager for the For Agent By Snakes repository.

Usage:
    python tools/archive.py add PATH --slug NAME --title "Title" --summary "..." --push
    python tools/archive.py update NAME --push
    python tools/archive.py list
    python tools/archive.py render
    python tools/archive.py validate
    python tools/archive.py remove NAME --yes --push
    python tools/archive.py publish -m "Message"
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

SCHEMA = 1
REPO_ROOT = Path(__file__).resolve().parent.parent

ARCHIVE_JSON = "archive.json"
PROJECTS_DIR = "projects"
README = "README.md"
PROJECTS_README = "projects/README.md"
START_MARKER = "<!-- ARCHIVE:PROJECTS:START -->"
END_MARKER = "<!-- ARCHIVE:PROJECTS:END -->"

VALID_STATUSES = ("idea", "prototype", "in-progress", "working", "released", "archived")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

# Build/cache/VCS folders that should never be copied into an archive snapshot.
IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".cache",
    ".parcel-cache",
    ".next",
    ".nuxt",
    ".turbo",
    "dist",
    "build",
    "coverage",
    "htmlcov",
    "target",
    "obj",
}

# Files that are safe to skip silently (generated / OS junk).
IGNORED_FILE_GLOBS = (
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
    "*.pyc",
    "*.pyo",
    "*.log",
    ".archiveignore",
)

# Files that are skipped for safety and reported in the project README.
SECRET_FILE_GLOBS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.jks",
    "*.keystore",
    "id_rsa",
    "id_rsa.*",
    "id_ed25519",
    "id_ed25519.*",
)


class ArchiveError(Exception):
    """Raised when an archive operation cannot be completed."""


def today() -> str:
    return date.today().isoformat()


def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def md_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def parse_tags(value: str | None) -> list[str]:
    if not value:
        return []
    return [tag.strip() for tag in value.split(",") if tag.strip()]


def is_git_url(value: str) -> bool:
    if re.match(r"^git@[^:]+:.+", value):
        return True
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https", "ssh", "git"} and bool(parsed.netloc) and bool(parsed.path)


def matches_any(name: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(name, pattern) for pattern in patterns)


def custom_ignored(rel: Path, is_dir: bool, patterns: list[str]) -> bool:
    rel_posix = rel.as_posix()
    for raw in patterns:
        pattern = raw.strip()
        if not pattern or pattern.startswith("#"):
            continue
        dir_only = pattern.endswith("/")
        pattern = pattern.rstrip("/")
        if dir_only and not is_dir:
            continue
        if "/" in pattern:
            if fnmatch.fnmatch(rel_posix, pattern) or rel_posix.startswith(pattern + "/"):
                return True
        elif any(fnmatch.fnmatch(part, pattern) for part in rel.parts):
            return True
    return False


def load_custom_ignores(source: Path) -> list[str]:
    ignore_file = source / ".archiveignore"
    if not ignore_file.is_file():
        return []
    return ignore_file.read_text(encoding="utf-8", errors="replace").splitlines()


def collect_files(source: Path, max_bytes: int) -> dict:
    """Collect files to copy, skipping VCS/build folders, secrets, symlinks and huge files."""
    patterns = load_custom_ignores(source)
    files: list[tuple[Path, Path]] = []
    skipped_large: list[dict] = []
    skipped_sensitive: list[str] = []
    skipped_symlinks: list[str] = []

    for dirpath, dirnames, filenames in os.walk(source, followlinks=False):
        current = Path(dirpath)
        kept_dirs = []
        for name in sorted(dirnames):
            full = current / name
            rel = full.relative_to(source)
            if name in IGNORED_DIRS or custom_ignored(rel, True, patterns):
                continue
            if full.is_symlink():
                skipped_symlinks.append(rel.as_posix() + "/")
                continue
            kept_dirs.append(name)
        dirnames[:] = kept_dirs

        for name in sorted(filenames):
            full = current / name
            rel = full.relative_to(source)
            rel_posix = rel.as_posix()
            if custom_ignored(rel, False, patterns):
                continue
            if matches_any(name, IGNORED_FILE_GLOBS):
                continue
            if matches_any(name, SECRET_FILE_GLOBS):
                skipped_sensitive.append(rel_posix)
                continue
            if full.is_symlink():
                skipped_symlinks.append(rel_posix)
                continue
            try:
                size = full.stat().st_size
            except OSError:
                continue
            if size > max_bytes:
                skipped_large.append({"path": rel_posix, "size_bytes": size})
                continue
            files.append((full, rel))

    return {
        "files": files,
        "skipped_large": skipped_large,
        "skipped_sensitive": skipped_sensitive,
        "skipped_symlinks": skipped_symlinks,
    }


def replace_marker_block(text: str, block: str) -> str:
    start = text.find(START_MARKER)
    end = text.find(END_MARKER)
    if start == -1 or end == -1 or end < start:
        raise ArchiveError(f"README.md is missing the {START_MARKER} / {END_MARKER} markers.")
    return text[: start + len(START_MARKER)] + "\n" + block.rstrip("\n") + "\n" + text[end:]


def render_index(entries: list[dict], link_prefix: str) -> str:
    if not entries:
        return "_No projects archived yet. Add the first one with `python tools/archive.py add ...`._"

    lines = [
        "| # | Project | Status | Tags | Archived | Snapshot |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for number, entry in enumerate(sorted(entries, key=lambda item: item["title"].lower()), 1):
        slug = entry["slug"]
        title = md_cell(entry["title"])
        status = md_cell(entry["status"])
        tags = ", ".join(f"`{md_cell(tag)}`" for tag in entry.get("tags", [])) or "-"
        archived = md_cell(entry.get("archived_at", ""))
        snapshot = f"{entry.get('file_count', 0)} files, {format_size(entry.get('size_bytes', 0))}"
        lines.append(
            f"| {number} | [{title}]({link_prefix}{slug}/README.md) | `{status}` | {tags} | {archived} | {snapshot} |"
        )
    return "\n".join(lines)


def render_project_readme(entry: dict, has_source_readme: str | None) -> str:
    source = entry["source"]
    if source["type"] == "git":
        source_display = f"`{source['location']}`"
    else:
        source_display = f"`{source.get('relative') or source['location']}`"

    tags = ", ".join(f"`{tag}`" for tag in entry.get("tags", [])) or "_None_"
    summary = entry.get("summary") or "_No summary yet._"

    lines = [
        f"# {entry['title']}",
        "",
        f"> **Status:** `{entry['status']}` | **Archived:** {entry['archived_at']} | **Last updated:** {entry['updated_at']}",
        "> **For:** Agent | **By:** Snakes",
        f"> **Tags:** {tags}",
        "",
        "## Summary",
        "",
        summary,
        "",
        "## Snapshot",
        "",
        "| | |",
        "| --- | --- |",
        f"| Source | {source_display} |",
    ]
    if entry.get("repo_url"):
        lines.append(f"| Repo | {entry['repo_url']} |")
    lines += [
        f"| Snapshot | [`source/`](source/) |",
        f"| Files | {entry.get('file_count', 0)} |",
        f"| Size | {format_size(entry.get('size_bytes', 0))} |",
        f"| Archived | {entry['archived_at']} |",
        f"| Last synced | {entry['updated_at']} |",
        "",
        "## Source README",
        "",
    ]

    if has_source_readme:
        lines.append(f"The original project README is archived at [`source/{has_source_readme}`](source/{has_source_readme}).")
    else:
        lines.append("The source project had no README file when it was archived.")

    skipped_large = entry.get("skipped_large") or []
    skipped_sensitive = entry.get("skipped_sensitive") or []
    skipped_symlinks = entry.get("skipped_symlinks") or []
    if skipped_large or skipped_sensitive or skipped_symlinks:
        lines += ["", "## Skipped during archiving", ""]
        if skipped_sensitive:
            lines.append("- Sensitive-looking files (not copied): " + ", ".join(f"`{p}`" for p in skipped_sensitive))
        if skipped_large:
            shown = ", ".join(f"`{item['path']}` ({format_size(item['size_bytes'])})" for item in skipped_large[:15])
            extra = f" and {len(skipped_large) - 15} more" if len(skipped_large) > 15 else ""
            lines.append("- Files larger than the limit (not copied): " + shown + extra)
        if skipped_symlinks:
            shown = ", ".join(f"`{p}`" for p in skipped_symlinks[:15])
            extra = f" and {len(skipped_symlinks) - 15} more" if len(skipped_symlinks) > 15 else ""
            lines.append("- Symlinks (not copied): " + shown + extra)

    lines += [
        "",
        "## Archive metadata",
        "",
        "- [`ARCHIVE.json`](ARCHIVE.json) - machine-readable snapshot record",
        "",
    ]
    return "\n".join(lines)


def detect_repo_url(path: Path) -> str | None:
    if not (path / ".git").exists():
        return None
    result = subprocess.run(
        ["git", "-C", str(path), "config", "--get", "remote.origin.url"],
        text=True,
        capture_output=True,
        check=False,
    )
    url = result.stdout.strip()
    return url or None


def find_source_readme(snapshot: Path) -> str | None:
    for name in ("README.md", "readme.md", "README.MD", "README.rst", "README.txt"):
        if (snapshot / name).is_file():
            return name
    return None


class Archive:
    def __init__(self, root: Path = REPO_ROOT):
        self.root = Path(root).resolve()
        self.archive_json = self.root / ARCHIVE_JSON
        self.projects_dir = self.root / PROJECTS_DIR
        self.readme = self.root / README
        self.projects_readme = self.root / PROJECTS_README

    # ------------------------------------------------------------------ state
    def load(self) -> dict:
        if not self.archive_json.is_file():
            raise ArchiveError(f"Missing {self.archive_json}. Run this from the archive repo.")
        try:
            data = json.loads(self.archive_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ArchiveError(f"{ARCHIVE_JSON} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("projects"), list):
            raise ArchiveError(f"{ARCHIVE_JSON} must contain a 'projects' list.")
        return data

    def save(self, data: dict) -> None:
        data["projects"] = sorted(data["projects"], key=lambda item: item["slug"])
        data["updated_at"] = today()
        self.archive_json.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def find(self, data: dict, slug: str) -> dict:
        for entry in data["projects"]:
            if entry["slug"] == slug:
                return entry
        raise ArchiveError(f"No archived project named '{slug}'. Run 'python tools/archive.py list'.")

    # --------------------------------------------------------------- sources
    def prepare_source(self, source: str) -> tuple[Path, dict, str | None]:
        """Return (local path to copy, source metadata, temp dir to clean up)."""
        if is_git_url(source):
            temp_dir = tempfile.mkdtemp(prefix="agent-archive-")
            clone_dir = Path(temp_dir) / "repo"
            result = subprocess.run(
                ["git", "clone", "--depth", "1", source, str(clone_dir)],
                text=True,
                capture_output=True,
                check=False,
            )
            if result.returncode != 0:
                shutil.rmtree(temp_dir, ignore_errors=True)
                raise ArchiveError(f"git clone failed for {source}: {result.stderr.strip()}")
            return clone_dir, {"type": "git", "location": source}, temp_dir

        path = Path(source).expanduser().resolve()
        if not path.is_dir():
            raise ArchiveError(f"Source folder not found: {path}")
        if path.is_relative_to(self.root) or self.root.is_relative_to(path):
            raise ArchiveError("Refusing to archive the archive repository itself (or a folder containing it).")
        try:
            relative = Path(os.path.relpath(path, self.root)).as_posix()
        except ValueError:
            relative = None
        info = {"type": "local", "location": str(path)}
        if relative:
            info["relative"] = relative
        return path, info, None

    def resolve_update_source(self, entry: dict, override: str | None) -> str:
        if override:
            return override
        source = entry["source"]
        if source["type"] == "git":
            return source["location"]
        relative = source.get("relative")
        if relative:
            candidate = (self.root / relative).resolve()
            if candidate.exists():
                return str(candidate)
        return source["location"]

    def copy_snapshot(self, source: Path, dest: Path, max_bytes: int) -> dict:
        collected = collect_files(source, max_bytes)
        files = collected["files"]
        if not files:
            raise ArchiveError(
                "No files to archive (everything was ignored, empty, too large, or sensitive-looking)."
            )
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        total = 0
        for src_file, rel in files:
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, target)
            total += src_file.stat().st_size
        return {
            "file_count": len(files),
            "size_bytes": total,
            "skipped_large": collected["skipped_large"],
            "skipped_sensitive": collected["skipped_sensitive"],
            "skipped_symlinks": collected["skipped_symlinks"],
        }

    # --------------------------------------------------------------- actions
    def add(
        self,
        source: str,
        slug: str,
        title: str,
        summary: str = "",
        status: str = "in-progress",
        tags: list[str] | None = None,
        max_file_mb: float = 50.0,
        repo_url: str | None = None,
    ) -> dict:
        if not SLUG_RE.match(slug):
            raise ArchiveError("Slug must be lowercase letters, digits and hyphens (example: skyblock-api-watch).")
        if not title.strip():
            raise ArchiveError("Title cannot be empty.")
        if status not in VALID_STATUSES:
            raise ArchiveError(f"Status must be one of: {', '.join(VALID_STATUSES)}")
        data = self.load()
        if any(entry["slug"] == slug for entry in data["projects"]):
            raise ArchiveError(f"A project named '{slug}' is already archived. Use 'update {slug}' instead.")

        src_path, source_info, temp_dir = self.prepare_source(source)
        try:
            snapshot = self.projects_dir / slug / "source"
            copied = self.copy_snapshot(src_path, snapshot, int(max_file_mb * 1024 * 1024))
            if repo_url is None:
                repo_url = detect_repo_url(src_path)
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)

        stamp = today()
        entry = {
            "slug": slug,
            "title": title.strip(),
            "summary": summary.strip(),
            "status": status,
            "tags": tags or [],
            "archived_at": stamp,
            "updated_at": stamp,
            "source": source_info,
            "repo_url": repo_url,
            "snapshot": f"{PROJECTS_DIR}/{slug}/source",
            **copied,
        }
        data["projects"].append(entry)
        self.save(data)
        self.write_project_files(entry, data)
        return entry

    def update(
        self,
        slug: str,
        source: str | None = None,
        title: str | None = None,
        summary: str | None = None,
        status: str | None = None,
        tags: list[str] | None = None,
        max_file_mb: float = 50.0,
        repo_url: str | None = None,
    ) -> dict:
        data = self.load()
        entry = self.find(data, slug)
        if status is not None and status not in VALID_STATUSES:
            raise ArchiveError(f"Status must be one of: {', '.join(VALID_STATUSES)}")
        if title is not None and not title.strip():
            raise ArchiveError("Title cannot be empty.")

        source_input = self.resolve_update_source(entry, source)
        src_path, source_info, temp_dir = self.prepare_source(source_input)
        try:
            copied = self.copy_snapshot(
                src_path, self.projects_dir / slug / "source", int(max_file_mb * 1024 * 1024)
            )
            detected_url = detect_repo_url(src_path)
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)

        entry["source"] = source_info
        entry["updated_at"] = today()
        entry.update(copied)
        if title is not None:
            entry["title"] = title.strip()
        if summary is not None:
            entry["summary"] = summary.strip()
        if status is not None:
            entry["status"] = status
        if tags is not None:
            entry["tags"] = tags
        if repo_url is not None:
            entry["repo_url"] = repo_url
        elif detected_url:
            entry["repo_url"] = detected_url

        self.save(data)
        self.write_project_files(entry, data)
        return entry

    def remove(self, slug: str) -> dict:
        data = self.load()
        entry = self.find(data, slug)
        folder = self.projects_dir / slug
        if folder.exists():
            shutil.rmtree(folder)
        data["projects"] = [item for item in data["projects"] if item["slug"] != slug]
        self.save(data)
        self.render_all(data)
        return entry

    # -------------------------------------------------------------- rendering
    def write_project_files(self, entry: dict, data: dict) -> None:
        folder = self.projects_dir / entry["slug"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "ARCHIVE.json").write_text(
            json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        source_readme = find_source_readme(folder / "source")
        (folder / "README.md").write_text(
            render_project_readme(entry, source_readme), encoding="utf-8"
        )
        self.render_all(data)

    def render_all(self, data: dict | None = None) -> None:
        if data is None:
            data = self.load()
        entries = data["projects"]
        for entry in entries:
            folder = self.projects_dir / entry["slug"]
            if folder.is_dir():
                (folder / "ARCHIVE.json").write_text(
                    json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )
                (folder / "README.md").write_text(
                    render_project_readme(entry, find_source_readme(folder / "source")), encoding="utf-8"
                )
        if not self.readme.is_file():
            raise ArchiveError(f"Missing {self.readme}.")
        root_text = self.readme.read_text(encoding="utf-8")
        new_root = replace_marker_block(root_text, render_index(entries, "projects/"))
        self.readme.write_text(new_root, encoding="utf-8")

        projects_text = "# Archived Projects\n\n"
        projects_text += "Every project Snakes has archived for Agent. Each folder holds a point-in-time snapshot in `source/` and a machine-readable `ARCHIVE.json`.\n\n"
        projects_text += render_index(entries, "") + "\n"
        self.projects_readme.write_text(projects_text, encoding="utf-8")

    # ------------------------------------------------------------- validation
    def validate(self) -> list[str]:
        errors: list[str] = []
        try:
            data = self.load()
        except ArchiveError as exc:
            return [str(exc)]

        if data.get("schema") != SCHEMA:
            errors.append(f"archive.json schema must be {SCHEMA}.")

        entries = data["projects"]
        seen: set[str] = set()
        for entry in entries:
            slug = entry.get("slug", "")
            if not SLUG_RE.match(slug):
                errors.append(f"Invalid slug: {slug!r}")
                continue
            if slug in seen:
                errors.append(f"Duplicate slug: {slug}")
            seen.add(slug)
            if entry.get("status") not in VALID_STATUSES:
                errors.append(f"{slug}: invalid status {entry.get('status')!r}")
            folder = self.projects_dir / slug
            if not folder.is_dir():
                errors.append(f"{slug}: missing folder {PROJECTS_DIR}/{slug}")
                continue
            snapshot = folder / "source"
            if not snapshot.is_dir():
                errors.append(f"{slug}: missing snapshot folder source/")
            else:
                actual_files = [p for p in snapshot.rglob("*") if p.is_file()]
                if not actual_files:
                    errors.append(f"{slug}: snapshot is empty")
                elif len(actual_files) != entry.get("file_count"):
                    errors.append(
                        f"{slug}: file_count is {entry.get('file_count')} but snapshot has {len(actual_files)} files"
                    )
            meta_path = folder / "ARCHIVE.json"
            if not meta_path.is_file():
                errors.append(f"{slug}: missing ARCHIVE.json")
            else:
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    if meta != entry:
                        errors.append(f"{slug}: ARCHIVE.json is out of sync with archive.json")
                except json.JSONDecodeError as exc:
                    errors.append(f"{slug}: ARCHIVE.json is invalid JSON: {exc}")
            readme_path = folder / "README.md"
            if not readme_path.is_file():
                errors.append(f"{slug}: missing README.md")
            else:
                readme_text = readme_path.read_text(encoding="utf-8")
                expected = render_project_readme(entry, find_source_readme(snapshot))
                if readme_text != expected:
                    errors.append(f"{slug}: README.md is out of date; run 'python tools/archive.py render'")

        if self.projects_dir.is_dir():
            extra = sorted(
                path.name
                for path in self.projects_dir.iterdir()
                if path.is_dir() and path.name not in seen
            )
            if extra:
                errors.append("Folders in projects/ not listed in archive.json: " + ", ".join(extra))

        if not self.readme.is_file():
            errors.append("Missing README.md")
        else:
            root_text = self.readme.read_text(encoding="utf-8")
            try:
                expected_root = replace_marker_block(root_text, render_index(entries, "projects/"))
                if root_text != expected_root:
                    errors.append("README.md project index is out of date; run 'python tools/archive.py render'")
            except ArchiveError as exc:
                errors.append(str(exc))

        if not self.projects_readme.is_file():
            errors.append("Missing projects/README.md")
        else:
            expected_projects = "# Archived Projects\n\n"
            expected_projects += "Every project Snakes has archived for Agent. Each folder holds a point-in-time snapshot in `source/` and a machine-readable `ARCHIVE.json`.\n\n"
            expected_projects += render_index(entries, "") + "\n"
            if self.projects_readme.read_text(encoding="utf-8") != expected_projects:
                errors.append("projects/README.md is out of date; run 'python tools/archive.py render'")

        return errors

    # ------------------------------------------------------------------- git
    def _git(self, *args: str) -> subprocess.CompletedProcess:
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            raise ArchiveError(f"git {' '.join(args)} failed: {(result.stderr or result.stdout).strip()}")
        return result

    def publish(self, message: str, push: bool = True) -> bool:
        if not (self.root / ".git").exists():
            raise ArchiveError("This folder is not a git repository yet.")
        self._git("add", "-A")
        if not self._git("status", "--porcelain").stdout.strip():
            print("Nothing to commit.")
            return False
        commit = self._git("commit", "-m", message)
        print(commit.stdout.strip())
        if push:
            self._git("push", "-u", "origin", "HEAD")
            print("Pushed to origin.")
        return True


def init_archive(root: Path) -> None:
    """Create a minimal archive scaffold. Used by tests and first-time setup."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / PROJECTS_DIR).mkdir(exist_ok=True)
    (root / ARCHIVE_JSON).write_text(
        json.dumps(
            {
                "schema": SCHEMA,
                "repo": "For-Agent-By-Snakes",
                "owner": "Snakes",
                "for": "Agent",
                "description": "A living archive of projects Snakes makes for Agent.",
                "updated_at": today(),
                "projects": [],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (root / README).write_text(
        "# For Agent By Snakes\n\n"
        "A living archive of projects Snakes makes for Agent.\n\n"
        "## Archived projects\n\n"
        f"{START_MARKER}\n"
        f"{END_MARKER}\n",
        encoding="utf-8",
    )
    archive = Archive(root)
    archive.render_all()


# ---------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage the For Agent By Snakes project archive.")
    parser.add_argument("--root", default=None, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="Archive a new project snapshot.")
    add.add_argument("source", help="Local project folder or git URL.")
    add.add_argument("--slug", required=True, help="Folder name (lowercase-with-hyphens).")
    add.add_argument("--title", required=True)
    add.add_argument("--summary", default="", help="Short plain-English description.")
    add.add_argument("--status", default="in-progress", choices=VALID_STATUSES)
    add.add_argument("--tags", default="", help="Comma-separated tags, e.g. hypixel-skyblock,api")
    add.add_argument("--max-file-mb", type=float, default=50.0, help="Skip files larger than this (default 50).")
    add.add_argument("--repo-url", default=None, help="Optional source repository URL.")
    add.add_argument("--commit", action="store_true", help="Commit the archive changes.")
    add.add_argument("--push", action="store_true", help="Commit and push to origin (implies --commit).")

    update = sub.add_parser("update", help="Refresh an archived project from its source.")
    update.add_argument("slug")
    update.add_argument("--from", dest="source", default=None, help="New local folder or git URL.")
    update.add_argument("--title", default=None)
    update.add_argument("--summary", default=None)
    update.add_argument("--status", default=None, choices=VALID_STATUSES)
    update.add_argument("--tags", default=None, help="Comma-separated tags; replaces existing tags.")
    update.add_argument("--max-file-mb", type=float, default=50.0)
    update.add_argument("--repo-url", default=None)
    update.add_argument("--commit", action="store_true")
    update.add_argument("--push", action="store_true")

    remove = sub.add_parser("remove", help="Remove a project and its snapshot from the archive.")
    remove.add_argument("slug")
    remove.add_argument("--yes", action="store_true", help="Skip the confirmation prompt.")
    remove.add_argument("--commit", action="store_true")
    remove.add_argument("--push", action="store_true")

    publish = sub.add_parser("publish", help="Commit and push any archive changes.")
    publish.add_argument("-m", "--message", default="Update archive")
    publish.add_argument("--no-push", action="store_true", help="Commit only, do not push.")

    sub.add_parser("list", help="List archived projects.")
    sub.add_parser("render", help="Regenerate README indexes from archive.json.")
    sub.add_parser("validate", help="Check archive integrity and generated indexes.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    archive = Archive(Path(args.root).resolve()) if args.root else Archive()

    try:
        if args.command == "add":
            entry = archive.add(
                source=args.source,
                slug=args.slug,
                title=args.title,
                summary=args.summary,
                status=args.status,
                tags=parse_tags(args.tags),
                max_file_mb=args.max_file_mb,
                repo_url=args.repo_url,
            )
            print(
                f"Archived '{entry['slug']}' ({entry['file_count']} files, {format_size(entry['size_bytes'])})."
            )
            if args.push or args.commit:
                archive.publish(f"Archive project: {entry['title']}", push=args.push)

        elif args.command == "update":
            entry = archive.update(
                slug=args.slug,
                source=args.source,
                title=args.title,
                summary=args.summary,
                status=args.status,
                tags=parse_tags(args.tags) if args.tags is not None else None,
                max_file_mb=args.max_file_mb,
                repo_url=args.repo_url,
            )
            print(
                f"Updated '{entry['slug']}' ({entry['file_count']} files, {format_size(entry['size_bytes'])})."
            )
            if args.push or args.commit:
                archive.publish(f"Update archive snapshot: {entry['title']}", push=args.push)

        elif args.command == "remove":
            if not args.yes:
                answer = input(f"Remove '{args.slug}' and its archived snapshot? [y/N] ").strip().lower()
                if answer not in {"y", "yes"}:
                    print("Cancelled.")
                    return 0
            entry = archive.remove(args.slug)
            print(f"Removed '{entry['slug']}'.")
            if args.push or args.commit:
                archive.publish(f"Remove archived project: {entry['title']}", push=args.push)

        elif args.command == "publish":
            archive.publish(args.message, push=not args.no_push)

        elif args.command == "list":
            data = archive.load()
            if not data["projects"]:
                print("No projects archived yet.")
            else:
                for entry in sorted(data["projects"], key=lambda item: item["title"].lower()):
                    tags = ", ".join(entry.get("tags", [])) or "-"
                    print(
                        f"{entry['slug']:<28} {entry['status']:<12} {entry['file_count']:>5} files  "
                        f"{format_size(entry['size_bytes']):>10}  [{tags}]  {entry['title']}"
                    )

        elif args.command == "render":
            archive.render_all()
            print("Regenerated README indexes.")

        elif args.command == "validate":
            errors = archive.validate()
            if errors:
                print("Archive validation failed:", file=sys.stderr)
                for error in errors:
                    print(f"  - {error}", file=sys.stderr)
                return 1
            data = archive.load()
            total_files = sum(entry.get("file_count", 0) for entry in data["projects"])
            total_size = sum(entry.get("size_bytes", 0) for entry in data["projects"])
            print(
                f"Archive OK: {len(data['projects'])} project(s), {total_files} file(s), {format_size(total_size)}."
            )

    except ArchiveError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
