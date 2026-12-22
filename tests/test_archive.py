from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from archive import Archive, ArchiveError, init_archive  # noqa: E402


class ArchiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "archive"
        init_archive(self.root)
        self.archive = Archive(self.root)

        self.source = self.tmp / "skyblock-tool"
        (self.source / "assets").mkdir(parents=True)
        (self.source / "node_modules" / "pkg").mkdir(parents=True)
        (self.source / "README.md").write_text("# Skyblock Tool\n\nOriginal readme.\n", encoding="utf-8")
        (self.source / "main.py").write_text("print('hello skyblock')\n", encoding="utf-8")
        (self.source / "assets" / "icon.bin").write_bytes(b"\x00\x01\x02")
        (self.source / "node_modules" / "pkg" / "index.js").write_text("junk\n", encoding="utf-8")
        (self.source / ".env").write_text("SECRET=do-not-copy\n", encoding="utf-8")
        (self.source / "big.bin").write_bytes(b"x" * 5000)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def add_project(self, **overrides):
        kwargs = dict(
            source=str(self.source),
            slug="skyblock-tool",
            title="Skyblock Tool",
            summary="A small Skyblock helper for Agent.",
            status="in-progress",
            tags=["hypixel-skyblock", "agent"],
            max_file_mb=0.001,  # 1 KB, so big.bin is skipped
        )
        kwargs.update(overrides)
        return self.archive.add(**kwargs)

    def test_add_creates_snapshot_metadata_and_indexes(self):
        entry = self.add_project()

        snapshot = self.root / "projects" / "skyblock-tool" / "source"
        self.assertTrue((snapshot / "main.py").is_file())
        self.assertTrue((snapshot / "README.md").is_file())
        self.assertTrue((snapshot / "assets" / "icon.bin").is_file())
        self.assertFalse((snapshot / "node_modules").exists())
        self.assertFalse((snapshot / ".env").exists())
        self.assertFalse((snapshot / "big.bin").exists())
        self.assertFalse((snapshot / ".git").exists())

        self.assertEqual(entry["file_count"], 3)
        self.assertEqual(entry["skipped_sensitive"], [".env"])
        self.assertEqual([item["path"] for item in entry["skipped_large"]], ["big.bin"])
        self.assertEqual(entry["tags"], ["hypixel-skyblock", "agent"])

        project_readme = (self.root / "projects" / "skyblock-tool" / "README.md").read_text(encoding="utf-8")
        self.assertIn("# Skyblock Tool", project_readme)
        self.assertIn("A small Skyblock helper for Agent.", project_readme)
        self.assertIn("source/README.md", project_readme)
        self.assertIn(".env", project_readme)
        self.assertIn("big.bin", project_readme)

        root_readme = (self.root / "README.md").read_text(encoding="utf-8")
        self.assertIn("[Skyblock Tool](projects/skyblock-tool/README.md)", root_readme)
        self.assertIn("`hypixel-skyblock`", root_readme)

        data = json.loads((self.root / "archive.json").read_text(encoding="utf-8"))
        self.assertEqual([p["slug"] for p in data["projects"]], ["skyblock-tool"])
        self.assertEqual(self.archive.validate(), [])

    def test_update_refreshes_snapshot_and_metadata(self):
        first = self.add_project()
        (self.source / "main.py").write_text("print('updated')\n", encoding="utf-8")
        (self.source / "new_file.txt").write_text("new\n", encoding="utf-8")

        updated = self.archive.update(
            "skyblock-tool",
            summary="Updated summary.",
            status="working",
            max_file_mb=0.001,
        )

        snapshot = self.root / "projects" / "skyblock-tool" / "source"
        self.assertEqual((snapshot / "main.py").read_text(encoding="utf-8"), "print('updated')\n")
        self.assertTrue((snapshot / "new_file.txt").is_file())
        self.assertEqual(updated["file_count"], 4)
        self.assertEqual(updated["archived_at"], first["archived_at"])
        self.assertEqual(updated["status"], "working")
        self.assertEqual(updated["summary"], "Updated summary.")
        self.assertIn("Updated summary.", (self.root / "projects" / "skyblock-tool" / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(self.archive.validate(), [])

    def test_duplicate_slug_and_bad_slug_are_rejected(self):
        self.add_project()
        with self.assertRaises(ArchiveError):
            self.add_project()
        with self.assertRaises(ArchiveError):
            self.add_project(slug="Bad Slug!")

    def test_remove_deletes_snapshot_and_updates_indexes(self):
        self.add_project()
        self.archive.remove("skyblock-tool")
        self.assertFalse((self.root / "projects" / "skyblock-tool").exists())
        self.assertNotIn("Skyblock Tool", (self.root / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(self.archive.load()["projects"], [])
        self.assertEqual(self.archive.validate(), [])

    def test_validate_detects_tampering_and_render_repairs_it(self):
        self.add_project()

        root_readme = self.root / "README.md"
        root_readme.write_text(root_readme.read_text(encoding="utf-8").replace("Skyblock Tool", "Tampered"), encoding="utf-8")
        project_readme = self.root / "projects" / "skyblock-tool" / "README.md"
        project_readme.write_text("# Wrong\n", encoding="utf-8")
        (self.root / "projects" / "skyblock-tool" / "source" / "extra.txt").write_text("extra", encoding="utf-8")

        errors = self.archive.validate()
        self.assertTrue(any("README.md project index is out of date" in error for error in errors))
        self.assertTrue(any("README.md is out of date" in error for error in errors))
        self.assertTrue(any("file_count" in error for error in errors))

        self.archive.render_all()
        errors = self.archive.validate()
        self.assertEqual(len(errors), 1)
        self.assertIn("file_count", errors[0])

    def test_custom_archiveignore(self):
        (self.source / ".archiveignore").write_text("# skip drafts and temp files\ndrafts/\n*.tmp\n", encoding="utf-8")
        (self.source / "drafts").mkdir()
        (self.source / "drafts" / "notes.md").write_text("draft\n", encoding="utf-8")
        (self.source / "scratch.tmp").write_text("temp\n", encoding="utf-8")

        entry = self.add_project()

        snapshot = self.root / "projects" / "skyblock-tool" / "source"
        self.assertFalse((snapshot / "drafts").exists())
        self.assertFalse((snapshot / "scratch.tmp").exists())
        self.assertFalse((snapshot / ".archiveignore").exists())
        self.assertEqual(entry["file_count"], 3)

    def test_refuses_to_archive_archive_or_its_parent(self):
        with self.assertRaises(ArchiveError):
            self.archive.add(str(self.root), slug="self", title="Self")
        with self.assertRaises(ArchiveError):
            self.archive.add(str(self.tmp), slug="parent", title="Parent")

    def test_git_url_detection(self):
        from archive import is_git_url

        self.assertTrue(is_git_url("https://github.com/BountyHunterCrypto/example.git"))
        self.assertTrue(is_git_url("git@github.com:BountyHunterCrypto/example.git"))
        self.assertFalse(is_git_url(r"C:\Users\ryanm\project"))
        self.assertFalse(is_git_url("../project"))


if __name__ == "__main__":
    unittest.main()
