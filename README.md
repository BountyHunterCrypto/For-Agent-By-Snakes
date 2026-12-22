# For Agent By Snakes

> **A living archive of projects Snakes makes for Agent.**

**Owner:** Snakes (`BountyHunterCrypto`)  
**Made for:** Agent  
**Status:** Active - 1 project archived (Agent's Skyblock Mod Kit)  
**Visibility:** Public

---

## What this is

This repo is the single place where every project Snakes makes that is related to his friend **Agent** gets archived. Each project gets its own folder under [`projects/`](projects/) with a point-in-time snapshot of its files, a short summary, and machine-readable metadata.

Projects can be anything: Hypixel Skyblock tools, mod ideas, API experiments, bots, notes, prototypes, or full apps. If it was made for or with Agent, it belongs here.

> **Why not just link to the original repos?** Original projects change, get force-pushed, or disappear. The snapshot in `projects/<name>/source/` is the archived copy. The original source path or git URL is recorded so the snapshot can be refreshed later.

---

## Archived projects

<!-- ARCHIVE:PROJECTS:START -->
| # | Project | Status | Tags | Archived | Snapshot |
| --- | --- | --- | --- | --- | --- |
| 1 | [Agent's Skyblock Mod Kit](projects/agent-skyblock-mod-kit/README.md) | `working` | `hypixel-skyblock`, `agent`, `fabric`, `mods`, `automation`, `api` | 2026-12-22 | 9 files, 94.6 KB |
<!-- ARCHIVE:PROJECTS:END -->

---

## Add a project

Requirements: Python 3.10+ and Git.

From this repo's folder, run:

```powershell
# Archive a local project folder and push the archive to GitHub
python tools/archive.py add "..\my-skyblock-project" `
  --slug my-skyblock-project `
  --title "My Skyblock Project" `
  --summary "One or two sentences explaining what it does and why Agent would care." `
  --status in-progress `
  --tags hypixel-skyblock,agent `
  --push
```

Or archive straight from a git URL:

```powershell
python tools/archive.py add "https://github.com/BountyHunterCrypto/example-project.git" `
  --slug example-project `
  --title "Example Project" `
  --summary "What it does." `
  --tags hypixel-skyblock `
  --push
```

Drop `--push` to update the archive locally first, then publish when ready:

```powershell
python tools/archive.py publish -m "Archive project: My Skyblock Project"
```

### Status values

`idea` | `prototype` | `in-progress` | `working` | `released` | `archived`

### What gets copied

- All project files **except** VCS/build/cache folders (`.git`, `node_modules`, `__pycache__`, `.venv`, `dist`, `build`, `target`, etc.).
- Symlinks are skipped.
- Files matching `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, and SSH private-key names are skipped and listed in the project README.
- Files larger than **50 MB** are skipped by default and listed in the project README. Change the limit with `--max-file-mb`.
- Add a `.archiveignore` file to the project root for extra ignore patterns (one glob per line, `#` for comments).

The snapshot, generated README, and `ARCHIVE.json` all live in `projects/<slug>/`.

---

## Everyday commands

```powershell
# See what is archived
python tools/archive.py list

# Refresh an archived project from its recorded source
python tools/archive.py update my-skyblock-project --push

# Refresh from a new location or git URL
python tools/archive.py update my-skyblock-project --from "..\moved-project" --push

# Change details without re-copying files
python tools/archive.py update my-skyblock-project --status working --summary "New summary." --push

# Regenerate every README/index from archive.json
python tools/archive.py render

# Check that everything matches (also runs in GitHub Actions)
python tools/archive.py validate

# Remove a project and its snapshot
python tools/archive.py remove my-skyblock-project --yes --push

# Commit and push any archive change
python tools/archive.py publish -m "Update archive"
```

---

## How the archive is laid out

```text
For-Agent-By-Snakes/
  README.md                  Front door + generated project index
  archive.json               Master registry of archived projects
  projects/
    README.md                Generated project index
    <slug>/
      README.md              Generated summary, source info, and snapshot stats
      ARCHIVE.json           Copy of this project's registry entry
      source/                Point-in-time snapshot of the project files
  tools/
    archive.py               Add / update / remove / validate / publish
  tests/
    test_archive.py          Automated checks for the archive tool
  .github/workflows/
    validate.yml             CI check on every push
```

`README.md`, `projects/README.md`, `projects/<slug>/README.md`, and `projects/<slug>/ARCHIVE.json` are generated. Edit `archive.json` or use `archive.py` instead of hand-editing them, then run `python tools/archive.py render`.

---

## Notes for future projects

1. Make the project wherever you normally work.
2. Archive it here with `archive.py add ... --push`.
3. Use `--tags hypixel-skyblock` for Skyblock projects so they are easy to find.
4. When the project changes, run `archive.py update <slug> --push`.
5. Never commit real API keys, tokens, `.env` files, or session secrets. The archiver skips common secret filenames, but it cannot catch a key pasted into a normal source file.

### If you are an AI agent working in this repo

- Use `python tools/archive.py` instead of copying folders by hand.
- Run `python tools/archive.py validate` before committing.
- Keep `archive.json` and the generated files in sync with `python tools/archive.py render`.
- This repository is public: never commit secrets, tokens, `.env` files, or private project data. Do not add collaborators unless Snakes asks.
- Do not commit secrets. Check `git diff --cached` before pushing.
