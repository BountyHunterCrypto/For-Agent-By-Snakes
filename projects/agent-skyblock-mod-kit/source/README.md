# Agent's Skyblock Mod Kit

> **Status:** Working - installer tested against live Modrinth data on 2026-12-22
> **Category:** Hypixel SkyBlock / Minecraft Fabric mods / setup automation
> **For:** Agent | **By:** Snakes

## What is it?

A complete, automated setup for the Hypixel SkyBlock Fabric mods Agent actually uses - **Skyblocker** and **SkyHanni** - including every required dependency, optional upgrades worth adding, full step-by-step install instructions, and a code-level review of the Hypixel API bugs both mods run into.

Instead of manually hunting jars and versions, one command resolves the right Fabric builds for your Minecraft version, downloads them from Modrinth's official CDN, checks every SHA-512 hash, backs up old jars, and installs everything into `.minecraft\mods`.

## 30-second quick start (Windows)

```powershell
# 1. One-time: install Java 25 and Fabric Loader for Minecraft 26.2 (see INSTALL.md).

# 2. From this folder: install Agent's mods + required dependencies + safe performance mods
.\install-agent-mods.ps1
```

The default profile is **recommended**:

- **Skyblocker** (what Agent uses)
- **SkyHanni** (what Agent uses)
- **Fabric API**, **Fabric Language Kotlin**, **Hypixel Mod API** (required dependencies)
- **Mod Menu**, **Sodium**, **ImmediatelyFast**, **Lithium** (safe, high-value additions)

Then launch the **Fabric 26.2** profile and open `/skyblocker` and `/sh` in-game.

## Documentation

| File | What it covers |
| --- | --- |
| [INSTALL.md](INSTALL.md) | Full install guide for Vanilla Launcher, Prism Launcher, and Modrinth App; Java 25, Fabric, RAM, running the installer, verifying, updating, troubleshooting. |
| [MODS.md](MODS.md) | Every mod in the kit, required dependencies, optional mods to add, what to skip, and why. |
| [CODE-REVIEW.md](CODE-REVIEW.md) | Code-level review of Skyblocker and SkyHanni API handling, concrete bugs found, and improvements/features worth adding. |
| [mods.json](mods.json) | Dated pinned snapshot of the full 26.2 plan (versions, filenames, sizes, SHA-512 hashes, dependencies). |

## Profiles

| Profile | Mods | Use when |
| --- | --- | --- |
| `core` | Skyblocker + SkyHanni + required dependencies | You want exactly what Agent uses and nothing else. |
| `recommended` (default) | `core` + Mod Menu + Sodium + ImmediatelyFast + Lithium | Normal play. Best balance of features, stability, and FPS. |
| `extras` | `recommended` + Bazaar Utils + SkyOcean + Odin + Aaron's Mod | You want more SkyBlock QoL and accept extra mods (Odin is beta). |

```powershell
# See what would be installed without changing anything
python skyblock_setup.py plan --mc-version 26.2 --profile recommended

# Install the full extras set
python skyblock_setup.py install --mc-version 26.2 --profile extras

# Verify installed jars against expected SHA-512 hashes
python skyblock_setup.py status --mc-version 26.2 --profile recommended

# Update later by re-running install (old jars are moved to .minecraft\mods-backups\<timestamp>)
python skyblock_setup.py install --mc-version 26.2 --profile recommended

# Use a custom mods folder (Prism / Modrinth App / multi-instance setups)
python skyblock_setup.py install --mods-dir "C:\path\to\instance\minecraft\mods"
```

## Current versions (2026-12-22)

| Mod | 26.2 build | Type |
| --- | --- | --- |
| Skyblocker (`skyblocker-liap`) | `v6.11.0+26.2` | release |
| SkyHanni | `9.10.0` | beta (SkyHanni ships current builds as beta) |
| Fabric API | `0.161.2+26.2` | release |
| Fabric Language Kotlin | `1.14.4+kotlin.2.5.0` | release |
| Hypixel Mod API | `1.0.3+build.1+mc26.1` | release |
| Mod Menu | `20.0.5` | release |
| Sodium | `mc26.2-0.9.4-fabric` | release |
| ImmediatelyFast | `1.16.6+26.2-fabric` | release |
| Lithium | `mc26.2-0.25.3-fabric` | release |

For Minecraft **26.3**, Skyblocker only has a beta (`v6.12.0-beta.3+26.3`) right now. The installer handles that automatically with `--channel auto`; use `--mc-version 26.3` if Agent is already on 26.3. See [MODS.md](MODS.md) for the full table.

## What the installer does

1. Reads Modrinth metadata (no API key needed).
2. Picks the newest compatible Fabric build for the chosen Minecraft version.
3. Recursively resolves **required** dependencies (ignores optional/embedded ones).
4. Downloads jars to a temp file and verifies **SHA-512** and size before replacing anything.
5. Moves older versions of managed mods to `.minecraft\mods-backups\<timestamp>\`.
6. Writes `.minecraft\agent-skyblock-mods.json` so future runs know exactly what it manages.
7. Never touches unrelated jars in your mods folder.

## Quick code-review takeaways

The full review is in [CODE-REVIEW.md](CODE-REVIEW.md). The short version:

- **Skyblocker** routes most Hypixel API calls through its own proxy (`hysky.de`) with player-key authentication and good token refresh, but `Http.sendCacheableGetRequest` reads the full response with no retry - a single connection reset or gzip failure breaks features like price tooltips (see Skyblocker issue #2570). Its profile cache also drops data on API errors instead of serving stale data.
- **SkyHanni** sends `Cache-Control: no-cache` / `Pragma: no-cache` on every request and executes requests once with no general retry/backoff. Only the Bazaar fetcher has custom backoff (15 seconds x3, then 15 minutes), and the Hypixel Mod API wrapper swallows packet exceptions silently.
- **Best improvements to build/upstream:** a shared retry + jitter + `Retry-After` layer, stale-while-revalidate disk cache for API resources, single-flight request deduplication, a circuit breaker, and an in-game/API health diagnostic command that shows status, latency, cache age, and last good data.

## Files

```text
agent-skyblock-mod-kit/
  README.md                  This file
  INSTALL.md                 Full setup walkthrough
  MODS.md                    Mod list, dependencies, optional additions
  CODE-REVIEW.md             API/code findings and improvement plan
  mods.json                  Pinned 26.2 extras plan with hashes
  skyblock_setup.py          Plan / install / status / snapshot CLI
  install-agent-mods.ps1     Windows one-command wrapper
  api_health.py              Public Hypixel API health probe (diagnose "is it Hypixel or the mod?")
  tests/
    test_skyblock_setup.py   6 unit tests
```

## Verification notes

- Tested on 2026-12-22 against the live Modrinth API for Minecraft 26.2 and 26.3 plans.
- Ran a real install of the 26.2 `recommended` profile into a temporary mods folder: 10 jars downloaded, SHA-512 verified, 2 dummy old jars backed up, unrelated jar untouched, second run reported all up to date, `status` reported all 10 OK.
- Unit tests: 6 passed.
- Ran `api_health.py` live on 2026-12-22: all public Hypixel endpoints returned HTTP 403 with Hypixel's "temporarily blocked" page from this PC's network (an IP-level block, not a mod bug). The probe reports this clearly; see [CODE-REVIEW.md](CODE-REVIEW.md).
- Not verified: launching Minecraft on Agent's actual PC or in-game behavior of each mod. Follow the checklist in [INSTALL.md](INSTALL.md) after installing.

## Open questions / known gaps

- Which Minecraft version does Agent actually launch - **26.2** (Skyblocker stable) or **26.3** (Skyblocker beta)? The kit defaults to 26.2; pass `--mc-version 26.3` if needed.
- Does Agent use Vanilla Launcher, Prism, or Modrinth App? The installer can target any mods folder with `--mods-dir`.
- SkyHanni's current builds are beta; if Agent wants release-only, use `--channel stable` (older SkyHanni 9.0.0 on 26.2).
