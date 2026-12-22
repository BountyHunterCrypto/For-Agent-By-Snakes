#!/usr/bin/env python3
"""Agent's Skyblock Mod Kit - one-command installer for Agent's Hypixel SkyBlock mods.

Resolves Skyblocker + SkyHanni and every required dependency from Modrinth for the
chosen Minecraft version, downloads the jars, verifies SHA-512, backs up replaced
jars, and writes an install manifest.

Examples:
    python skyblock_setup.py plan --mc-version 26.2 --profile recommended
    python skyblock_setup.py install --mc-version 26.2 --profile recommended
    python skyblock_setup.py status --mc-version 26.2 --profile recommended
    python skyblock_setup.py snapshot --mc-version 26.2 --profile extras --out mods.json

Python 3.10+, standard library only. No Modrinth API key is needed.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

API_BASE = "https://api.modrinth.com/v2"
USER_AGENT = "For-Agent-By-Snakes-SkyblockSetup/1.0 (https://github.com/BountyHunterCrypto/For-Agent-By-Snakes)"
DEFAULT_MC_VERSION = "26.2"
MANIFEST_NAME = "agent-skyblock-mods.json"

# Root mods per profile. Dependencies are resolved automatically from Modrinth.
PROFILES: dict[str, list[str]] = {
    "core": ["skyblocker-liap", "skyhanni"],
    "recommended": ["skyblocker-liap", "skyhanni", "modmenu", "sodium", "immediatelyfast", "lithium"],
    "extras": [
        "skyblocker-liap",
        "skyhanni",
        "modmenu",
        "sodium",
        "immediatelyfast",
        "lithium",
        "bazaar-utils",
        "skyocean",
        "odin",
        "aaron-mod",
    ],
}

# Mods that ship their current builds as betas. With --channel auto, prefer the newest
# release-or-beta build for these instead of falling back to an older stable release.
BETA_FIRST_SLUGS = {"skyhanni"}

# Fallback filename patterns used to find and back up older jars before a manifest exists.
MANAGED_PATTERNS: dict[str, list[str]] = {
    "skyblocker-liap": ["skyblocker-*.jar"],
    "skyhanni": ["SkyHanni-*.jar"],
    "fabric-api": ["fabric-api-*.jar"],
    "fabric-language-kotlin": ["fabric-language-kotlin-*.jar"],
    "hypixel-mod-api": ["HypixelModAPI-*.jar"],
    "modmenu": ["modmenu-*.jar"],
    "sodium": ["sodium-fabric-*.jar"],
    "immediatelyfast": ["ImmediatelyFast-*.jar"],
    "lithium": ["lithium-fabric-*.jar"],
    "bazaar-utils": ["bazaarutils-*.jar"],
    "skyocean": ["SkyOcean-*.jar"],
    "odin": ["Odin-*.jar"],
    "aaron-mod": ["aaron-mod-*.jar"],
    "yacl": ["yet_another_config_lib_v3-*.jar", "yacl-*.jar"],
    "placeholder-api": ["placeholder-api-*.jar"],
}


class SetupError(Exception):
    """Raised when the setup cannot be planned or installed safely."""


def clean_text(value: str) -> str:
    """Remove control characters (some Modrinth titles contain them) and collapse whitespace."""
    cleaned = "".join(ch if ch.isprintable() else " " for ch in value)
    return " ".join(cleaned.split())


def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def default_mods_dir() -> Path:
    system = platform.system()
    if system == "Windows":
        appdata = os.environ.get("APPDATA")
        if not appdata:
            raise SetupError("APPDATA is not set. Pass --mods-dir explicitly.")
        return Path(appdata) / ".minecraft" / "mods"
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "minecraft" / "mods"
    return Path.home() / ".minecraft" / "mods"


def sha512_file(path: Path) -> str:
    digest = hashlib.sha512()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class ModrinthClient:
    """Tiny read-only Modrinth API client with in-memory caching."""

    def __init__(self, timeout: int = 30, fetch_json: Callable[[str], Any] | None = None):
        self.timeout = timeout
        self._fetch_json = fetch_json or self._default_fetch_json
        self._projects: dict[str, dict] = {}
        self._versions: dict[str, list[dict]] = {}

    def _default_fetch_json(self, url: str) -> Any:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise SetupError(f"Modrinth API returned HTTP {exc.code} for {url}") from exc
        except urllib.error.URLError as exc:
            raise SetupError(f"Could not reach Modrinth API: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise SetupError(f"Modrinth API returned invalid JSON for {url}") from exc

    def get_project(self, project_id_or_slug: str) -> dict:
        key = project_id_or_slug.lower()
        if key not in self._projects:
            project = self._fetch_json(f"{API_BASE}/project/{project_id_or_slug}")
            if not isinstance(project, dict) or not project.get("id"):
                raise SetupError(f"Unexpected Modrinth project response for {project_id_or_slug}")
            self._projects[key] = project
            self._projects[project["id"].lower()] = project
            self._projects[project["slug"].lower()] = project
        return self._projects[key]

    def get_versions(self, project_id_or_slug: str) -> list[dict]:
        project = self.get_project(project_id_or_slug)
        project_id = project["id"]
        if project_id not in self._versions:
            versions = self._fetch_json(f"{API_BASE}/project/{project_id}/version")
            if not isinstance(versions, list):
                raise SetupError(f"Unexpected Modrinth versions response for {project['slug']}")
            self._versions[project_id] = versions
        return self._versions[project_id]


def pick_version(
    versions: list[dict],
    mc_version: str,
    channel: str = "auto",
    slug: str | None = None,
) -> dict | None:
    """Pick the newest Fabric version for mc_version according to channel.

    auto: prefer release, then beta, then alpha (except beta-first mods like SkyHanni,
          where the newest release-or-beta build wins).
    stable: release only.
    beta: release or beta, newest first.
    """
    candidates = [
        version
        for version in versions
        if "fabric" in (version.get("loaders") or []) and mc_version in (version.get("game_versions") or [])
    ]
    if not candidates:
        return None

    releases = [v for v in candidates if v.get("version_type") == "release"]
    betas = [v for v in candidates if v.get("version_type") == "beta"]
    alphas = [v for v in candidates if v.get("version_type") == "alpha"]

    if channel == "stable":
        pool = releases
    elif channel == "beta":
        pool = releases + betas
    elif channel == "auto":
        if slug in BETA_FIRST_SLUGS:
            pool = releases + betas
        else:
            pool = releases or betas or alphas
    else:
        raise SetupError(f"Unknown channel: {channel}")

    if not pool:
        return None
    return sorted(pool, key=lambda item: item.get("date_published", ""), reverse=True)[0]


def primary_file(version: dict) -> dict:
    files = version.get("files") or []
    if not files:
        raise SetupError(f"Version {version.get('version_number')} has no downloadable files.")
    for file in files:
        if file.get("primary"):
            return file
    return files[0]


def resolve_plan(
    client: ModrinthClient,
    root_slugs: list[str],
    mc_version: str,
    channel: str = "auto",
) -> list[dict]:
    """Resolve root mods and all required dependencies into an ordered plan."""
    resolved: dict[str, dict] = {}
    required_by: dict[str, set[str]] = defaultdict(set)
    queue: deque[str] = deque(root_slugs)

    while queue:
        slug = queue.popleft()
        if slug in resolved:
            continue

        project = client.get_project(slug)
        canonical_slug = project["slug"]
        if canonical_slug in resolved:
            continue

        versions = client.get_versions(project["id"])
        version = pick_version(versions, mc_version, channel, slug=canonical_slug)
        if version is None:
            hint = ""
            if channel == "stable":
                hint = " Try --channel auto or --channel beta."
            raise SetupError(
                f"No Fabric version of {clean_text(project.get('title', canonical_slug))} ({canonical_slug}) "
                f"for Minecraft {mc_version} on channel '{channel}'.{hint}"
            )

        file = primary_file(version)
        sha512 = (file.get("hashes") or {}).get("sha512")
        if not sha512:
            raise SetupError(f"{canonical_slug} {version.get('version_number')} has no SHA-512 hash; refusing to download.")
        url = file.get("url")
        if not url:
            raise SetupError(f"{canonical_slug} {version.get('version_number')} has no download URL.")

        dependencies: list[str] = []
        for dependency in version.get("dependencies") or []:
            if dependency.get("dependency_type") != "required":
                continue
            dep_id = dependency.get("project_id")
            if not dep_id:
                continue
            dep_project = client.get_project(dep_id)
            dep_slug = dep_project["slug"]
            if dep_slug not in dependencies:
                dependencies.append(dep_slug)
            required_by[dep_slug].add(canonical_slug)
            if dep_slug not in resolved:
                queue.append(dep_slug)

        resolved[canonical_slug] = {
            "slug": canonical_slug,
            "project_id": project["id"],
            "title": clean_text(project.get("title", canonical_slug)),
            "version_number": version.get("version_number", ""),
            "version_type": version.get("version_type", ""),
            "date_published": version.get("date_published", ""),
            "filename": file.get("filename") or f"{canonical_slug}.jar",
            "url": url,
            "size": int(file.get("size") or 0),
            "sha512": sha512,
            "dependencies": dependencies,
        }

    plan: list[dict] = []
    for entry in resolved.values():
        entry["required_by"] = sorted(required_by.get(entry["slug"], set()))
        plan.append(entry)
    return plan


def build_manifest(plan: list[dict], mc_version: str, profile: str, channel: str) -> dict:
    return {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "minecraft_version": mc_version,
        "profile": profile,
        "channel": channel,
        "mods": plan,
    }


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def download_file(url: str, target: Path, expected_sha512: str, expected_size: int = 0) -> None:
    """Download url to target atomically after verifying SHA-512 (and size when known)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".part", dir=str(target.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        digest = hashlib.sha512()
        total = 0
        try:
            with urllib.request.urlopen(request, timeout=120) as response, open(tmp_path, "wb") as handle:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    digest.update(chunk)
                    total += len(chunk)
        except urllib.error.HTTPError as exc:
            raise SetupError(f"Download failed (HTTP {exc.code}): {url}") from exc
        except urllib.error.URLError as exc:
            raise SetupError(f"Download failed: {url}: {exc.reason}") from exc

        actual = digest.hexdigest()
        if actual != expected_sha512:
            raise SetupError(
                f"SHA-512 mismatch for {target.name}: expected {expected_sha512}, got {actual}. Nothing was replaced."
            )
        if expected_size and total != expected_size:
            raise SetupError(
                f"Size mismatch for {target.name}: expected {expected_size} bytes, got {total}. Nothing was replaced."
            )
        os.replace(tmp_path, target)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def _find_existing_jars(mods_dir: Path, entry: dict, previous: dict | None) -> set[str]:
    found: set[str] = set()
    if previous and previous.get("filename"):
        found.add(previous["filename"])
    for pattern in MANAGED_PATTERNS.get(entry["slug"], []):
        for path in mods_dir.glob(pattern):
            if path.is_file():
                found.add(path.name)
    found.discard(entry["filename"])
    return found


def install_plan(
    plan: list[dict],
    mods_dir: Path,
    mc_version: str,
    profile: str,
    channel: str,
    backup_dir: Path | None = None,
    dry_run: bool = False,
    downloader: Callable[[str, Path, str, int], None] = download_file,
) -> dict:
    """Install/refresh every jar in plan, backing up replaced jars first."""
    mods_dir = Path(mods_dir)
    manifest_path = mods_dir.parent / MANIFEST_NAME
    previous_manifest: dict = {}
    if manifest_path.is_file():
        try:
            previous_manifest = load_json(manifest_path)
        except (OSError, json.JSONDecodeError):
            previous_manifest = {}
    previous_by_slug = {
        item.get("slug"): item for item in previous_manifest.get("mods", []) if isinstance(item, dict)
    }

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = Path(backup_dir) if backup_dir else mods_dir.parent / "mods-backups" / stamp
    results: list[dict] = []
    backed_up: list[str] = []

    for entry in plan:
        target = mods_dir / entry["filename"]
        old_jars = sorted(_find_existing_jars(mods_dir, entry, previous_by_slug.get(entry["slug"])))

        if dry_run:
            if target.is_file() and sha512_file(target) == entry["sha512"]:
                action = "up-to-date"
            else:
                action = "would-install"
            results.append({"slug": entry["slug"], "action": action, "file": entry["filename"], "old_jars": old_jars})
            continue

        mods_dir.mkdir(parents=True, exist_ok=True)
        for old_name in old_jars:
            old_path = mods_dir / old_name
            if old_path.is_file():
                backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old_path), str(backup_dir / old_name))
                backed_up.append(old_name)

        if target.is_file() and sha512_file(target) == entry["sha512"]:
            action = "up-to-date"
        else:
            downloader(entry["url"], target, entry["sha512"], entry["size"])
            action = "installed"
        results.append({"slug": entry["slug"], "action": action, "file": entry["filename"], "old_jars": old_jars})

    if not dry_run:
        manifest = build_manifest(plan, mc_version, profile, channel)
        manifest["installed_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        manifest["mods_dir"] = str(mods_dir)
        write_json(manifest_path, manifest)

    return {
        "mods_dir": str(mods_dir),
        "manifest": str(manifest_path),
        "backup_dir": str(backup_dir) if backed_up else None,
        "backed_up": backed_up,
        "results": results,
        "dry_run": dry_run,
    }


def status_plan(plan: list[dict], mods_dir: Path) -> list[dict]:
    results: list[dict] = []
    for entry in plan:
        target = Path(mods_dir) / entry["filename"]
        if not target.is_file():
            status = "missing"
        elif sha512_file(target) != entry["sha512"]:
            status = "hash-mismatch"
        else:
            status = "ok"
        results.append({"slug": entry["slug"], "status": status, "file": entry["filename"], "path": str(target)})
    return results


def print_plan(plan: list[dict], mc_version: str, profile: str, channel: str) -> None:
    print(f"Minecraft {mc_version} | profile={profile} | channel={channel}")
    print(f"{'Mod':<24} {'Version':<30} {'Type':<8} {'Size':>10}  File")
    print("-" * 110)
    for entry in plan:
        print(
            f"{entry['slug']:<24} {entry['version_number']:<30} {entry['version_type']:<8} "
            f"{format_size(entry['size']):>10}  {entry['filename']}"
        )
        if entry.get("dependencies"):
            print(f"{'':<24} requires: {', '.join(entry['dependencies'])}")
        if entry.get("required_by"):
            print(f"{'':<24} needed by: {', '.join(entry['required_by'])}")


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--mc-version", default=DEFAULT_MC_VERSION, help=f"Minecraft version (default {DEFAULT_MC_VERSION}).")
    parser.add_argument("--profile", choices=tuple(PROFILES), default="recommended", help="Mod set to install (default recommended).")
    parser.add_argument("--channel", choices=("auto", "stable", "beta"), default="auto", help="Version channel (default auto: release, else beta).")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Install/update Agent's Hypixel SkyBlock Fabric mods from Modrinth.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    plan_parser = sub.add_parser("plan", help="Show what would be installed; changes nothing.")
    add_common(plan_parser)

    install_parser = sub.add_parser("install", help="Download, verify, back up old jars, and install.")
    add_common(install_parser)
    install_parser.add_argument("--mods-dir", default=None, help="Minecraft mods folder (auto-detected by default).")
    install_parser.add_argument("--backup-dir", default=None, help="Where old jars are moved (default: <mods-dir>/../mods-backups/<timestamp>).")
    install_parser.add_argument("--dry-run", action="store_true", help="Show actions without writing anything.")

    status_parser = sub.add_parser("status", help="Check installed jars against the expected SHA-512 hashes.")
    add_common(status_parser)
    status_parser.add_argument("--mods-dir", default=None, help="Minecraft mods folder (auto-detected by default).")

    snapshot_parser = sub.add_parser("snapshot", help="Write the resolved plan to a pinned JSON manifest.")
    add_common(snapshot_parser)
    snapshot_parser.add_argument("--out", default="mods.json", help="Output JSON path (default mods.json).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        client = ModrinthClient()
        roots = PROFILES[args.profile]
        plan = resolve_plan(client, roots, args.mc_version, args.channel)

        if args.command == "plan":
            print_plan(plan, args.mc_version, args.profile, args.channel)
            print("\nNo files changed.")
            return 0

        if args.command == "snapshot":
            out = Path(args.out)
            write_json(out, build_manifest(plan, args.mc_version, args.profile, args.channel))
            print(f"Wrote {out} ({len(plan)} mods) for Minecraft {args.mc_version} / {args.profile}.")
            return 0

        mods_dir = Path(args.mods_dir).expanduser() if args.mods_dir else default_mods_dir()

        if args.command == "status":
            results = status_plan(plan, mods_dir)
            print_plan(plan, args.mc_version, args.profile, args.channel)
            print(f"\nMods folder: {mods_dir}")
            bad = 0
            for result in results:
                print(f"  {result['status']:<14} {result['file']}")
                if result["status"] != "ok":
                    bad += 1
            if bad:
                print(f"\n{bad} mod(s) missing or different from the pinned plan. Run 'install' to fix.")
                return 1
            print(f"\nAll {len(results)} mod(s) are installed and match their SHA-512 hashes.")
            return 0

        if args.command == "install":
            print_plan(plan, args.mc_version, args.profile, args.channel)
            result = install_plan(
                plan,
                mods_dir=mods_dir,
                mc_version=args.mc_version,
                profile=args.profile,
                channel=args.channel,
                backup_dir=Path(args.backup_dir).expanduser() if args.backup_dir else None,
                dry_run=args.dry_run,
            )
            print()
            if result["dry_run"]:
                for item in result["results"]:
                    old = f" (would back up: {', '.join(item['old_jars'])})" if item["old_jars"] else ""
                    print(f"  {item['action']:<14} {item['file']}{old}")
                print("\nDry run: no files changed.")
                return 0
            for item in result["results"]:
                print(f"  {item['action']:<14} {item['file']}")
            if result["backed_up"]:
                print(f"\nBacked up {len(result['backed_up'])} old jar(s) to: {result['backup_dir']}")
            print(f"Installed into: {result['mods_dir']}")
            print(f"Install manifest: {result['manifest']}")
            print("\nRestart Minecraft (Fabric profile) to load the mods.")
            return 0

    except SetupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
