# Mods - What Agent Uses and What to Add

Agent's current setup from the Discord conversation: **Skyblocker** and **SkyHanni**. His main complaint: *"I wish the api would stop being buggy."* This file explains what is required, what is safe to add, and what to skip.

All versions below are for **Minecraft 26.2 / Fabric** as of **2026-12-22**. The installer resolves live versions from Modrinth, so newer releases will be picked up automatically.

---

## 1. Core - what Agent uses plus required dependencies

| Mod | Modrinth slug | 26.2 version | Type | Why it is here |
| --- | --- | --- | --- | --- |
| **Skyblocker** | `skyblocker-liap` | `v6.11.0+26.2` | release | Agent's main SkyBlock mod: dungeons, hunting, foraging, Kuudra, item/armor customization, health/mana bars, puzzle solvers, party finder, profile viewer, and more. |
| **SkyHanni** | `skyhanni` | `9.10.0` | beta | Agent's second main mod: Garden, Slayer, Fishing, Bingo, Diana, Rift, Mining, GUIs, highlighters, chat reminders, scoreboard/tab customization. Current builds ship as beta. |
| **Fabric API** | `fabric-api` | `0.161.2+26.2` | release | Required by both Skyblocker and SkyHanni. |
| **Fabric Language Kotlin** | `fabric-language-kotlin` | `1.14.4+kotlin.2.5.0` | release | Required by both Skyblocker and SkyHanni (SkyHanni is Kotlin; Skyblocker also declares it as required). |
| **Hypixel Mod API** | `hypixel-mod-api` | `1.0.3+build.1+mc26.1` | release | Required by SkyHanni for real-time Hypixel location/event packets (less dependence on polling the HTTP API). |

That is the `core` profile - exactly what Agent needs to run Skyblocker + SkyHanni.

> **Skyblocker's Modrinth slug is `skyblocker-liap`, not `skyblocker`.** The old `skyblocker` project on Modrinth is a legacy 2021 mod for 1.16.5. Always use `skyblocker-liap`.

---

## 2. Recommended additions (default `recommended` profile)

These are low-risk, high-value additions. None of them replace Skyblocker or SkyHanni.

| Mod | Modrinth slug | 26.2 version | Why add it |
| --- | --- | --- | --- |
| **Mod Menu** | `modmenu` | `20.0.5` | Adds the in-game mod list and config buttons for Skyblocker/SkyHanni and every other mod. Skyblocker lists it as optional; SkyHanni's own install guide recommends it. |
| **Sodium** | `sodium` | `mc26.2-0.9.4-fabric` | Major FPS and frame-time improvement. Recommended by SkyHanni's installation guide. |
| **ImmediatelyFast** | `immediatelyfast` | `1.16.6+26.2-fabric` | Speeds up immediate-mode rendering (HUD, text, overlays) - complements Sodium, especially useful with SkyBlock HUD mods. |
| **Lithium** | `lithium` | `mc26.2-0.25.3-fabric` | Game-logic optimizations (ticking, entities, block updates) that reduce CPU load without changing gameplay. |

Dependencies pulled in automatically for this profile:

- **Text Placeholder API** (`placeholder-api` `3.1.0-beta.1+26.2`) - required by Mod Menu 20.0.5.

Why these are safe: they are widely used client-side performance/UI mods, not SkyBlock feature mods, so they do not compete with Skyblocker or SkyHanni for the same screens or chat messages.

---

## 3. Extras (`extras` profile) - more SkyBlock QoL

Install with:

```powershell
.\install-agent-mods.ps1 install --mc-version 26.2 --profile extras
```

| Mod | Modrinth slug | 26.2 version | What it adds | Caveats |
| --- | --- | --- | --- | --- |
| **Bazaar Utils** | `bazaar-utils` | `0.6.2-beta.5+mc26.2` | Bazaar-focused QoL: order outbid notifications, item bookmarks, custom buy-order amounts. Its Modrinth page says it is compatible with Skyblocker and SkyHanni. | Requires YACL (`yacl` `3.9.12+26.2-fabric`) and Fabric API; pulls YACL automatically. |
| **SkyOcean** | `skyocean` | `1.19.0` | Lightweight SkyBlock QoL that aims to improve the experience without replacing the big mods. | Requires Fabric API + Fabric Language Kotlin (already installed). Some feature overlap with Skyblocker/SkyHanni - check settings to avoid duplicate HUD elements. |
| **Odin** | `odin` | `0.3.6` | End-game Dungeons and Kuudra focused features. | **Beta**; may overlap with Skyblocker's dungeon/Kuudra features. Try it separately and remove if it clashes. |
| **Aaron's Mod** | `aaron-mod` | `3.1.1+26.2` | General vanilla + SkyBlock QoL features. | Some overlap with Skyblocker/SkyHanni; YACL is embedded. Disable duplicate features if both mods show the same info. |

Extras dependencies pulled in automatically: **YACL** (`yacl` `3.9.12+26.2-fabric`, required by Bazaar Utils).

---

## 4. Optional manual additions (not installed automatically)

| Item | Link | Notes |
| --- | --- | --- |
| **FurSky Reborn** (resource pack) | <https://modrinth.com/resourcepack/furfsky-reborn> | Popular SkyBlock texture pack. 26.2 build exists (`v2.0-pre.5`). Resource packs go in `.minecraft\resourcepacks`, not `mods`. |
| **Iris Shaders** | <https://modrinth.com/mod/iris> | Shader support for Sodium (`1.11.4+26.2-fabric` available). Optional; shaders cost FPS, so skip if the goal is maximum performance. |
| **Firmament** | <https://modrinth.com/mod/firmament> | NEU-inspired SkyBlock QOL mod, but as of 2026-12-22 its latest Modrinth build supports **26.1.2**, not 26.2. Do not install it on 26.2 until it updates. |

### What to skip / avoid

- **NotEnoughUpdates (NEU)** - a 1.8.9 Forge mod; does not work on modern Fabric 26.x. Do not mix it into this setup.
- **Old `skyblocker` Modrinth slug** - legacy 1.16.5 mod from 2021, not the current Skyblocker.
- **Random jars from Discord** - only use Modrinth/CurseForge/official GitHub releases. This kit verifies SHA-512 from Modrinth.
- **Stacking multiple mods that solve the exact same feature** (e.g., several dungeon solvers or several price overlays) - it causes duplicate HUD elements and can cause conflicts. Add one, test, then add another.

---

## 5. Minecraft 26.3 note

If Agent already plays on **26.3**, run:

```powershell
python skyblock_setup.py plan --mc-version 26.3 --profile recommended
python skyblock_setup.py install --mc-version 26.3 --profile recommended
```

As of 2026-12-22:

- **Skyblocker** has no 26.3 stable release yet; `--channel auto` selects `v6.12.0-beta.3+26.3`.
- **SkyHanni** has `9.10.0` for 26.3.
- **Fabric API** has `0.170.0+26.3`.
- Optional mods are resolved for 26.3 automatically; if one has no 26.3 build, the installer stops and tells you which one. Use `--profile core` on 26.3 if an extra lags behind.

---

## 6. Why these mods do not fix the "buggy API" complaint

None of the optional mods above repair the underlying API handling in Skyblocker or SkyHanni - they add features or FPS. The actual API issues and concrete fixes/features we could build or upstream are in [CODE-REVIEW.md](CODE-REVIEW.md).
