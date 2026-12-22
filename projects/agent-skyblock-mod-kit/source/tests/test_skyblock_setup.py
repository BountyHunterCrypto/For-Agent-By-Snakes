from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import skyblock_setup as setup  # noqa: E402


def sha512(data: bytes) -> str:
    return hashlib.sha512(data).hexdigest()


def version(number: str, vtype: str, game: list[str], date: str, deps: list[dict] | None = None, filename: str | None = None, content: bytes | None = None):
    data = content if content is not None else f"{number}-{'-'.join(game)}".encode()
    return {
        "version_number": number,
        "version_type": vtype,
        "loaders": ["fabric"],
        "game_versions": game,
        "date_published": date,
        "dependencies": deps or [],
        "files": [
            {
                "primary": True,
                "filename": filename or f"{number}.jar",
                "url": f"https://cdn.example/{number}.jar",
                "size": len(data),
                "hashes": {"sha512": sha512(data)},
            }
        ],
        "_content": data,
    }


class FakeClient:
    def __init__(self):
        self.projects = {
            "skyblocker-liap": {"id": "P_SB", "slug": "skyblocker-liap", "title": "Skyblocker \x07 Hypixel Skyblock"},
            "skyhanni": {"id": "P_SH", "slug": "skyhanni", "title": "SkyHanni for Hypixel SkyBlock"},
            "fabric-api": {"id": "P_FA", "slug": "fabric-api", "title": "Fabric API"},
            "fabric-language-kotlin": {"id": "P_FLK", "slug": "fabric-language-kotlin", "title": "Fabric Language Kotlin"},
            "hypixel-mod-api": {"id": "P_HMA", "slug": "hypixel-mod-api", "title": "Hypixel Mod API"},
            "modmenu": {"id": "P_MM", "slug": "modmenu", "title": "Mod Menu"},
            "yacl": {"id": "P_YACL", "slug": "yacl", "title": "YACL"},
        }
        self.by_id = {p["id"]: p for p in self.projects.values()}
        self.versions = {
            "skyblocker-liap": [
                version("v6.12.0-beta.3+26.2", "beta", ["26.2"], "2026-12-21", filename="skyblocker-6.12.0-beta.3+26.2.jar"),
                version(
                    "v6.11.0+26.2",
                    "release",
                    ["26.2"],
                    "2026-10-19",
                    filename="skyblocker-6.11.0+26.2.jar",
                    deps=[
                        {"dependency_type": "required", "project_id": "P_FA"},
                        {"dependency_type": "required", "project_id": "P_FLK"},
                        {"dependency_type": "optional", "project_id": "P_MM"},
                        {"dependency_type": "embedded", "project_id": "P_YACL"},
                    ],
                ),
                version("v6.12.0-beta.3+26.3", "beta", ["26.3"], "2026-12-21", filename="skyblocker-6.12.0-beta.3+26.3.jar"),
            ],
            "skyhanni": [
                version(
                    "9.10.0",
                    "beta",
                    ["26.2"],
                    "2026-12-22",
                    filename="SkyHanni-9.10.0-mc26.2.jar",
                    deps=[
                        {"dependency_type": "required", "project_id": "P_FA"},
                        {"dependency_type": "required", "project_id": "P_FLK"},
                        {"dependency_type": "required", "project_id": "P_HMA"},
                    ],
                ),
                version(
                    "9.0.0",
                    "release",
                    ["26.2"],
                    "2026-09-16",
                    filename="SkyHanni-9.0.0-mc26.2.jar",
                    deps=[
                        {"dependency_type": "required", "project_id": "P_FA"},
                        {"dependency_type": "required", "project_id": "P_FLK"},
                        {"dependency_type": "required", "project_id": "P_HMA"},
                    ],
                ),
            ],
            "fabric-api": [version("0.161.2+26.2", "release", ["26.2"], "2026-12-13", filename="fabric-api-0.161.2+26.2.jar")],
            "fabric-language-kotlin": [version("1.14.4+kotlin.2.5.0", "release", ["1.14", "26.2"], "2026-12-01", filename="fabric-language-kotlin-1.14.4+kotlin.2.5.0.jar")],
            "hypixel-mod-api": [version("1.0.3+build.1+mc26.1", "release", ["26.2", "26.3"], "2026-11-01", filename="HypixelModAPI-1.0.3+build.1+mc26.1.jar")],
            "modmenu": [version("20.0.5", "release", ["26.2"], "2026-12-01", filename="modmenu-20.0.5.jar", deps=[{"dependency_type": "required", "project_id": "P_FA"}])],
            "yacl": [version("3.9.12+26.2-fabric", "release", ["26.2"], "2026-12-01", filename="yet_another_config_lib_v3-3.9.12+26.2-fabric.jar")],
        }

    def get_project(self, key):
        if key in self.projects:
            return self.projects[key]
        return self.by_id[key]

    def get_versions(self, key):
        project = self.get_project(key)
        return self.versions[project["slug"]]


class SkyblockSetupTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()

    def test_pick_version_prefers_release_for_skyblocker_but_latest_beta_for_skyhanni(self):
        sb = setup.pick_version(self.client.versions["skyblocker-liap"], "26.2", "auto", slug="skyblocker-liap")
        sh = setup.pick_version(self.client.versions["skyhanni"], "26.2", "auto", slug="skyhanni")
        self.assertEqual(sb["version_number"], "v6.11.0+26.2")
        self.assertEqual(sh["version_number"], "9.10.0")

        # 26.3 has no Skyblocker release yet, so auto falls back to the newest beta.
        sb3 = setup.pick_version(self.client.versions["skyblocker-liap"], "26.3", "auto", slug="skyblocker-liap")
        self.assertEqual(sb3["version_number"], "v6.12.0-beta.3+26.3")

        # stable refuses to pick a beta-only build.
        self.assertIsNone(setup.pick_version(self.client.versions["skyblocker-liap"], "26.3", "stable", slug="skyblocker-liap"))
        self.assertEqual(
            setup.pick_version(self.client.versions["skyhanni"], "26.2", "stable", slug="skyhanni")["version_number"],
            "9.0.0",
        )

    def test_resolve_plan_adds_required_dependencies_only(self):
        plan = setup.resolve_plan(self.client, ["skyblocker-liap", "skyhanni"], "26.2", "auto")
        by_slug = {entry["slug"]: entry for entry in plan}
        self.assertEqual(
            set(by_slug),
            {"skyblocker-liap", "skyhanni", "fabric-api", "fabric-language-kotlin", "hypixel-mod-api"},
        )
        self.assertNotIn("modmenu", by_slug)  # optional dependency
        self.assertNotIn("yacl", by_slug)  # embedded dependency
        self.assertEqual(by_slug["skyblocker-liap"]["title"], "Skyblocker Hypixel Skyblock")  # control char removed
        self.assertEqual(by_slug["fabric-api"]["required_by"], ["skyblocker-liap", "skyhanni"])
        self.assertEqual(by_slug["hypixel-mod-api"]["required_by"], ["skyhanni"])

    def test_resolve_plan_errors_when_stable_is_unavailable(self):
        with self.assertRaises(setup.SetupError) as ctx:
            setup.resolve_plan(self.client, ["skyblocker-liap"], "26.3", "stable")
        self.assertIn("--channel auto", str(ctx.exception))

    def test_install_backs_up_old_jars_and_writes_manifest(self):
        plan = setup.resolve_plan(self.client, ["skyblocker-liap", "skyhanni"], "26.2", "auto")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mods_dir = root / "mods"
            mods_dir.mkdir()
            (mods_dir / "skyblocker-6.10.0+26.2.jar").write_bytes(b"old skyblocker")
            (mods_dir / "SkyHanni-9.9.0-mc26.2.jar").write_bytes(b"old skyhanni")
            (mods_dir / "keep-me.jar").write_bytes(b"unrelated")

            downloads = []

            def fake_download(url, target, expected_sha512, expected_size):
                downloads.append(target.name)
                target.write_bytes(f"downloaded:{url}".encode())

            # Build content/hashes matching what fake_download writes.
            for entry in plan:
                entry["sha512"] = sha512(f"downloaded:{entry['url']}".encode())
                entry["size"] = len(f"downloaded:{entry['url']}".encode())

            result = setup.install_plan(
                plan,
                mods_dir=mods_dir,
                mc_version="26.2",
                profile="core",
                channel="auto",
                backup_dir=root / "backups",
                downloader=fake_download,
            )

            self.assertTrue((mods_dir / "skyblocker-6.11.0+26.2.jar").is_file())
            self.assertTrue((mods_dir / "SkyHanni-9.10.0-mc26.2.jar").is_file())
            self.assertTrue((mods_dir / "fabric-api-0.161.2+26.2.jar").is_file())
            self.assertTrue((mods_dir / "keep-me.jar").is_file())
            self.assertFalse((mods_dir / "skyblocker-6.10.0+26.2.jar").exists())
            self.assertFalse((mods_dir / "SkyHanni-9.9.0-mc26.2.jar").exists())
            self.assertTrue((root / "backups" / "skyblocker-6.10.0+26.2.jar").is_file())
            self.assertTrue((root / "backups" / "SkyHanni-9.9.0-mc26.2.jar").is_file())
            self.assertEqual(len(downloads), len(plan))

            manifest_path = root / setup.MANIFEST_NAME
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["minecraft_version"], "26.2")
            self.assertEqual(len(manifest["mods"]), len(plan))

            # A second run should be a no-op and should not download again.
            downloads.clear()
            second = setup.install_plan(
                plan,
                mods_dir=mods_dir,
                mc_version="26.2",
                profile="core",
                channel="auto",
                backup_dir=root / "backups2",
                downloader=fake_download,
            )
            self.assertEqual(downloads, [])
            self.assertTrue(all(item["action"] == "up-to-date" for item in second["results"]))

            # status should now be all ok.
            statuses = setup.status_plan(plan, mods_dir)
            self.assertTrue(all(item["status"] == "ok" for item in statuses))

    def test_hash_mismatch_does_not_replace_existing_target(self):
        plan = setup.resolve_plan(self.client, ["skyblocker-liap"], "26.2", "auto")
        entry = plan[0]
        with tempfile.TemporaryDirectory() as tmp:
            mods_dir = Path(tmp) / "mods"
            mods_dir.mkdir()
            target = mods_dir / entry["filename"]
            target.write_bytes(b"old-but-same-name")
            entry["sha512"] = sha512(b"expected")

            def bad_download(url, path, expected_sha512, expected_size):
                tmp = path.with_suffix(".part-test")
                tmp.write_bytes(b"wrong")
                if sha512(tmp.read_bytes()) != expected_sha512:
                    tmp.unlink()
                    raise setup.SetupError("SHA-512 mismatch")
                tmp.replace(path)

            with self.assertRaises(setup.SetupError):
                setup.install_plan(
                    [entry],
                    mods_dir=mods_dir,
                    mc_version="26.2",
                    profile="core",
                    channel="auto",
                    backup_dir=Path(tmp) / "backups",
                    downloader=bad_download,
                )
            self.assertEqual(target.read_bytes(), b"old-but-same-name")

    def test_status_reports_missing_and_hash_mismatch(self):
        plan = setup.resolve_plan(self.client, ["skyblocker-liap"], "26.2", "auto")
        with tempfile.TemporaryDirectory() as tmp:
            mods_dir = Path(tmp) / "mods"
            mods_dir.mkdir()
            results = setup.status_plan(plan, mods_dir)
            self.assertTrue(all(item["status"] == "missing" for item in results))
            first = plan[0]
            (mods_dir / first["filename"]).write_bytes(b"tampered")
            results = setup.status_plan(plan, mods_dir)
            self.assertEqual(results[0]["status"], "hash-mismatch")


if __name__ == "__main__":
    unittest.main()
