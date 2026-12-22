# Install Agent's Skyblock Mods - Full Walkthrough

This guide takes you from a clean Minecraft install to Skyblocker + SkyHanni running on Hypixel SkyBlock. Follow **Part 1**, pick **one launcher** in Part 2, then run the installer in **Part 3**.

> **Target version:** Minecraft **26.2** with **Fabric** (recommended). If Agent already plays on **26.3**, the same steps work - pass `--mc-version 26.3` to the installer (Skyblocker will be a beta on 26.3).

---

## Part 1 - One-time prerequisites

### 1. Install Java 25

Minecraft 26.x Fabric mods need **Java 25**.

1. Open <https://adoptium.net/temurin/releases/?version=25>.
2. Download **Temurin 25 (LTS) - Windows x64 `.msi`** (or the installer for your OS).
3. Install it with the default options.
4. Open a new PowerShell window and check:

```powershell
java -version
```

You should see `openjdk version "25..."` (or newer).

### 2. Install Python 3.10+ (only needed for the automated installer)

Check:

```powershell
python --version
```

If that fails, install Python from <https://www.python.org/downloads/> and tick **"Add python.exe to PATH"** during setup. The installer uses only the Python standard library - no `pip install` needed.

### 3. Decide which mod set you want

| Profile | What gets installed |
| --- | --- |
| `core` | Skyblocker + SkyHanni + required dependencies (Fabric API, Fabric Language Kotlin, Hypixel Mod API) |
| `recommended` (default) | `core` + Mod Menu + Sodium + ImmediatelyFast + Lithium |
| `extras` | `recommended` + Bazaar Utils + SkyOcean + Odin + Aaron's Mod |

Start with `recommended`. Add `extras` later if Agent wants more SkyBlock QoL.

---

## Part 2 - Set up Fabric (choose your launcher)

### Option A - Vanilla Minecraft Launcher (Windows)

1. **Install Fabric Loader**
   - Open <https://fabricmc.net/use/installer/>.
   - Download `fabric-installer-*.exe` and run it.
   - **Minecraft Version:** `26.2`
   - **Loader Version:** leave the latest selected.
   - **Install Location:** leave default (`%APPDATA%\.minecraft`).
   - Click **Install**. It creates a launcher profile named `fabric-loader-26.2`.

2. **Allocate enough RAM**
   - Open the Minecraft Launcher -> **Installations**.
   - Find the `fabric-loader-26.2` installation -> **...** -> **Edit** -> **More Options**.
   - In **JVM Arguments**, find `-Xmx2G` and change it to `-Xmx4G` (or `-Xmx6G` if using `extras` and the PC has 8 GB+ RAM).
   - Click **Save**.

3. **Create the mods folder** (the installer creates it if missing, but this makes the path easy to see):

```powershell
explorer "$env:APPDATA\.minecraft"
```

Create a folder named `mods` if it does not exist. Its full path is:

```text
%APPDATA%\.minecraft\mods
```

4. Continue to **Part 3**.

---

### Option B - Prism Launcher

1. Install Prism Launcher from <https://prismlauncher.org/download/>.
2. Click **Add Instance**.
   - **Name:** `SkyBlock 26.2`
   - **Minecraft:** `26.2`
   - **Loader:** `Fabric` -> pick the latest loader version.
   - Click **OK**.
3. Right-click the new instance -> **Edit**.
   - **Settings -> Java:** select Java 25 (`javac`/`java` 25), set **Maximum Memory** to at least `4096 MiB` (or `6144 MiB` for `extras`).
   - **Settings -> Minecraft:** leave the game directory default.
4. Find the instance's mods folder:
   - Right-click the instance -> **Folder**. This opens the instance folder.
   - The mods folder is `minecraft\mods` inside it (create it if missing).
   - Typical Windows path: `%APPDATA%\PrismLauncher\instances\SkyBlock 26.2\minecraft\mods`.
5. Continue to **Part 3** and pass `--mods-dir "<that path>"` to the installer.

---

### Option C - Modrinth App

1. Install the Modrinth App from <https://modrinth.com/app>.
2. Click **Create Instance**.
   - **Name:** `SkyBlock 26.2`
   - **Minecraft Version:** `26.2`
   - **Mod Loader:** `Fabric` (latest loader).
   - Click **Create**.
3. Open the instance -> **Settings -> Java**:
   - Select Java 25.
   - Set **Maximum Memory Allocation** to at least `4096 MB` (`6144 MB` for `extras`).
4. Click the instance -> **Open Folder** (or the folder icon) to find its directory. The mods folder is `mods` inside it.
5. Continue to **Part 3** and pass `--mods-dir "<that path>"` to the installer.

---

## Part 3 - Run the automated installer

Open PowerShell in the folder containing `skyblock_setup.py` and `install-agent-mods.ps1` (the project folder or a clone of it).

### 3.1 Preview first (changes nothing)

```powershell
python skyblock_setup.py plan --mc-version 26.2 --profile recommended
```

You should see a table like:

```text
skyblocker-liap   v6.11.0+26.2      release   19.08 MB  skyblocker-6.11.0+26.2.jar
skyhanni          9.10.0            beta      27.79 MB  SkyHanni-9.10.0-mc26.2.jar
...
```

### 3.2 Install (Vanilla Launcher default path)

```powershell
.\install-agent-mods.ps1
```

That is shorthand for:

```powershell
python skyblock_setup.py install --mc-version 26.2 --profile recommended
```

The installer will:

1. Resolve Skyblocker, SkyHanni, and all required dependencies for Minecraft 26.2.
2. Download each jar from Modrinth's CDN to a temporary file.
3. Verify the **SHA-512** hash and size before touching your mods folder.
4. Move any older managed jars (for example `skyblocker-6.10.4+26.2.jar`) into `%APPDATA%\.minecraft\mods-backups\<timestamp>\`.
5. Put the new jars in `%APPDATA%\.minecraft\mods`.
6. Write `%APPDATA%\.minecraft\agent-skyblock-mods.json` (the install manifest).

It does **not** touch unrelated mods in the folder.

### 3.3 Install into Prism / Modrinth App / custom folder

```powershell
# Prism example
python skyblock_setup.py install --mc-version 26.2 --profile recommended `
  --mods-dir "$env:APPDATA\PrismLauncher\instances\SkyBlock 26.2\minecraft\mods"
```

```powershell
# Modrinth App example (replace the instance name/folder with the real one)
python skyblock_setup.py install --mc-version 26.2 --profile recommended `
  --mods-dir "$env:APPDATA\com.modrinth.theseus\profiles\SkyBlock 26.2\mods"
```

If the path is wrong, the script will create it. Use the folder you found in Part 2.

### 3.4 Optional: install the extras

```powershell
.\install-agent-mods.ps1 install --mc-version 26.2 --profile extras
```

This adds Bazaar Utils, SkyOcean, Odin, and Aaron's Mod on top of `recommended`. See [MODS.md](MODS.md) for what each one does and its caveats.

### 3.5 Verify the install

```powershell
python skyblock_setup.py status --mc-version 26.2 --profile recommended
```

Expected: every jar prints `ok` and the final line says all mods match their SHA-512 hashes.

If you installed to a custom folder, add `--mods-dir "<path>"` to the status command too.

### 3.6 Launch and configure in-game

1. Start Minecraft with the **Fabric 26.2** profile.
2. In the title screen, open **Mods** (provided by Mod Menu in the `recommended`/`extras` profiles). You should see Skyblocker, SkyHanni, Fabric API, Fabric Language Kotlin, Hypixel Mod API, and the other installed mods enabled.
3. Join `mc.hypixel.net` and go to SkyBlock.
4. Configure the mods:
   - **Skyblocker:** run `/skyblocker` in chat (or Mod Menu -> Skyblocker).
   - **SkyHanni:** run `/sh` or `/skyhanni` in chat (or Mod Menu -> SkyHanni).
5. Suggested first check: open an item tooltip with a price (e.g., Bazaar/Auction House item) to confirm the API-backed price data loads. If prices are missing, see [CODE-REVIEW.md](CODE-REVIEW.md) and the troubleshooting table below.

---

## Part 4 - Updating later

Re-run the same install command:

```powershell
.\install-agent-mods.ps1
```

- If a newer compatible version exists, it downloads, verifies, backs up the old jar, and installs the new one.
- If everything is already current, every line says `up-to-date` and nothing is downloaded.
- After a Minecraft update (for example 26.2 -> 26.3), run with the new version:

```powershell
.\install-agent-mods.ps1 install --mc-version 26.3 --profile recommended
```

- If you want only stable releases (no betas), add `--channel stable`. On 26.2 that selects SkyHanni `9.0.0` instead of the newer `9.10.0` beta; on 26.3 it fails for Skyblocker until a stable 26.3 build exists.

### Rolling back a bad update

1. Close Minecraft.
2. Open `%APPDATA%\.minecraft\mods-backups\<timestamp>\`.
3. Delete the new jar(s) from `.minecraft\mods` and copy the old jar(s) back.
4. Relaunch.

---

## Manual install fallback (no Python)

If you cannot run the script, download the files from Modrinth manually. Every link below is official.

| Mod | Download page | Pick |
| --- | --- | --- |
| Skyblocker | <https://modrinth.com/mod/skyblocker-liap> | Latest **release** for 26.2 (`v6.11.0+26.2` as of 2026-12-22) |
| SkyHanni | <https://modrinth.com/mod/skyhanni> | Latest **26.2** build (`9.10.0` as of 2026-12-22) |
| Fabric API | <https://modrinth.com/mod/fabric-api> | Latest 26.2 release (`0.161.2+26.2`) |
| Fabric Language Kotlin | <https://modrinth.com/mod/fabric-language-kotlin> | Latest release (`1.14.4+kotlin.2.5.0`) |
| Hypixel Mod API | <https://modrinth.com/mod/hypixel-mod-api> | Latest release (`1.0.3+build.1+mc26.1`) |
| Mod Menu (optional) | <https://modrinth.com/mod/modmenu> | Latest 26.2 release (`20.0.5`) |
| Text Placeholder API (Mod Menu dependency) | <https://modrinth.com/mod/placeholder-api> | Latest 26.2 release (`3.1.0-beta.1+26.2`) |
| Sodium (optional) | <https://modrinth.com/mod/sodium> | Latest 26.2 Fabric release |
| ImmediatelyFast (optional) | <https://modrinth.com/mod/immediatelyfast> | Latest 26.2 Fabric release |
| Lithium (optional) | <https://modrinth.com/mod/lithium> | Latest 26.2 Fabric release |
| Bazaar Utils (extras) | <https://modrinth.com/mod/bazaar-utils> | Latest 26.2 release |
| SkyOcean (extras) | <https://modrinth.com/mod/skyocean> | Latest 26.2 release |
| Odin (extras, beta) | <https://modrinth.com/mod/odin> | Latest 26.2 build |
| Aaron's Mod (extras) | <https://modrinth.com/mod/aaron-mod> | Latest 26.2 release |

Rules for manual installs:

1. Close Minecraft.
2. Put all jars in the same `mods` folder.
3. **Delete older versions** of Skyblocker/SkyHanni/dependencies - do not keep two versions of the same mod.
4. Only download from the Modrinth pages above (or the official GitHub releases linked from them). Never run jars sent over Discord.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Minecraft crashes at startup or mods do not appear | Launched the vanilla profile instead of Fabric, or wrong Minecraft version | Launch the Fabric 26.2 profile; check Mod Menu shows Fabric mods. |
| "Requires Fabric Language Kotlin" / Kotlin errors | Missing dependency | Run the installer with the same profile again; confirm `fabric-language-kotlin-*.jar` is in `mods`. |
| "Requires Fabric API" / "requires Hypixel Mod API" | Missing dependency | Same as above; use `recommended` or `core` profile. |
| `install` says no version for Minecraft X | Wrong `--mc-version`, or a stable-only request where only beta exists | Use `26.2` for stable Skyblocker, or add `--channel auto` (default) for 26.3. |
| Duplicate-mod / "two versions" warnings | Old jars left in `mods` | Close Minecraft; remove old Skyblocker/SkyHanni/dependency jars, or let the installer back them up. |
| `python` is not recognized | Python not installed or not on PATH | Install Python 3.10+ with "Add to PATH", or use the manual install table. |
| PowerShell blocks `install-agent-mods.ps1` | Execution policy | Run `powershell -ExecutionPolicy Bypass -File .\install-agent-mods.ps1`, or call `python skyblock_setup.py install ...` directly. |
| `status` says `hash-mismatch` | Jar was modified/replaced | Run `install` again to re-download and verify. |
| Prices / API data missing in-game | Hypixel API or network/proxy issue | See [CODE-REVIEW.md](CODE-REVIEW.md); try `/shupdatebazaarprices` (SkyHanni) and check logs. |
| Low FPS / stutter | Render or memory limits | Keep Sodium + ImmediatelyFast + Lithium; set RAM to 4-6 GB; do not add heavy shaders unless needed. |
| Game runs out of memory | Default 2 GB allocation | Raise `-Xmx` to `-Xmx4G` or `-Xmx6G` in the launcher's JVM arguments. |

---

## Safety notes

- The installer downloads only from `cdn.modrinth.com` URLs returned by the official Modrinth API and verifies each jar's **SHA-512** before installing.
- It never downloads or runs arbitrary scripts from Discord or chat.
- The install manifest (`agent-skyblock-mods.json`) contains only mod names, versions, hashes, and paths - no Minecraft or Hypixel credentials.
- Mods are client-side; follow Hypixel's rules and use official mod sources only.
