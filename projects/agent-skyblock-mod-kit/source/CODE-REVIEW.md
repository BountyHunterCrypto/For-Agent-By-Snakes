# Code Review - Why the Hypixel API Feels Buggy in Skyblocker + SkyHanni

Agent's complaint: *"I wish the api would stop being buggy."* This review looks at the actual source of both mods to separate **Hypixel-side outages** from **client-side handling bugs**, then lists concrete improvements and new tools/mods worth adding.

## Scope

| Mod | Repo | Revision reviewed | Date |
| --- | --- | --- | --- |
| Skyblocker | <https://github.com/SkyblockerMod/Skyblocker> | `a82a6ab47ce2d773e2fc79404b54d01f7ffc2804` (`v6.12.0-beta.3`, 2026-12-21) | 2026-12-22 |
| SkyHanni | <https://github.com/SkyHanniStudios/SkyHanni> (`beta` branch) | `5c3cc8eee4714298d330ee4c9c045a9c34b297e7` (`9.10.0`, 2026-12-22) | 2026-12-22 |

Also checked: Skyblocker issue [#2570](https://github.com/SkyblockerMod/Skyblocker/issues/2570) ("No prices listed on the market and auction house", open, updated 2026-12-19), plus related price/tooltip issues [#2577](https://github.com/SkyblockerMod/Skyblocker/issues/2577) and [#2043](https://github.com/SkyblockerMod/Skyblocker/issues/2043).

---

## TL;DR

The API is not "one bug." There are three layers:

1. **Hypixel/network layer:** rate limits, Cloudflare blocks, connection resets, upstream `success=false` responses. Our `api_health.py` check from this PC on 2026-12-22 hit Hypixel's **"temporarily blocked" 403 page on every public endpoint** - that is an IP/network-level block, not a mod bug. It clears on its own or by changing network.
2. **Mod HTTP layer:** Skyblocker and SkyHanni use **different HTTP stacks**, each with **partial** retry/backoff and no shared stale-data policy. A single reset or 429 can blank a feature.
3. **Feature layer:** some features handle API failure well (SkyHanni Bazaar keeps last good prices; Skyblocker rotates its proxy auth token before expiry), while others drop data or swallow errors.

**Biggest wins:** a shared retry + jitter + `Retry-After` layer, stale-while-revalidate disk cache, single-flight request deduplication, and an API health/debug command. Those are upstream-friendly fixes that would make both mods feel much less buggy even when Hypixel is flaky.

---

## Findings

### F1 - Skyblocker: no retry around `readAllBytes()` in the shared HTTP client (High)

**Evidence**

- `src/main/java/de/hysky/skyblocker/utils/Http.java:104` reads the entire decoded body in one call:
  `String body = new String(decodedInputStream.readAllBytes());`
- The method has no retry, no stale-cache fallback, and no special handling for a connection reset mid-stream.
- Issue #2570's stack trace shows exactly this path:
  `Http.sendCacheableGetRequest` -> `GZIPInputStream.read` -> `Connection reset` -> `DataTooltipInfo.run`.
- `DataTooltipInfo.java:91` calls `Http.sendGetRequest(...)` for tooltip data, so when that request fails the price/tooltip feature simply has nothing to show.
- Only `ApiResponse.ratelimited()` exists (`Http.java:225`); it is not used by this method to retry.

**Impact:** one dropped connection or gzip reset during a price/item fetch = missing prices until the next successful request. On unstable networks or when Hypixel/proxy resets connections, this looks exactly like "the API is buggy."

**Fix:** wrap the send + body read in a retry loop for `IOException` / connection reset / HTTP 429 / 5xx, with exponential backoff + jitter and `Retry-After` support. Keep the previous successful response (in memory and on disk) and serve it as stale data while retrying.

---

### F2 - Skyblocker: profile cache throws away data on API failure (High)

**Evidence**

- `src/main/java/de/hysky/skyblocker/utils/ProfileUtils.java:20` uses a Guava `LoadingCache` with `expireAfterWrite(Duration.ofMinutes(5L))`.
- `fetchProfilesInternal` (`ProfileUtils.java:71-82`) throws on non-200, logs an error, and returns `null`.
- The caller then fails or returns `null`; the previous profile JSON is not kept as a stale fallback.

**Impact:** after 5 minutes, the next profile lookup during an API blip returns nothing even though a perfectly good profile was fetched minutes earlier. Profile viewer / profile-dependent features break during transient errors.

**Fix:** keep last-known-good data per UUID, refresh asynchronously, and on failure continue serving the stale value with an "updated Xm ago" marker. Only clear data on an explicit "player does not exist" response.

---

### F3 - Skyblocker: 429 retry only exists for Mojang name lookup, with fixed delay (Medium)

**Evidence**

- `src/main/java/de/hysky/skyblocker/utils/ApiUtils.java:52-53`: on 429, retries at most 3 times with `Thread.sleep(800)` - fixed 800 ms, ignores `Retry-After`.
- That retry is only in `name2UuidInternal`; Hypixel proxy requests in `Http.sendHypixelRequest` do not share it.

**Impact:** under real rate limiting, fixed 800 ms retries can make things worse (thundering herd) and still fail after 3 attempts; other endpoints get no retry at all.

**Fix:** centralize retry policy in `Http`; parse `Retry-After` (seconds or HTTP-date), use full-jitter exponential backoff, cap attempts, and coalesce concurrent requests for the same key.

---

### F4 - Skyblocker: mayor API gives up permanently after 5 failures (Medium)

**Evidence**

- `src/main/java/de/hysky/skyblocker/utils/mayor/MayorUtils.java:125-134`: retries after 5, 10, 20, 40, 80 minutes; after 5 failures it logs *"Stopping further retries until next reboot."*
- This is one of the better backoff implementations in the codebase, but the final stop is permanent for the session.

**Impact:** a long outage early in a session leaves mayor/perk data empty until the player restarts Minecraft.

**Fix:** after the fast-retry phase, fall back to a slow probe (e.g., every 30-60 minutes with jitter) instead of stopping forever, and show a clear "API unavailable, using stale mayor data" status.

---

### F5 - SkyHanni: every request disables HTTP caching and has no general retry/backoff (High)

**Evidence**

- `src/main/java/at/hannibal2/skyhanni/utils/api/ApiInternalUtils.kt:32-34` sets default headers:
  `Pragma: no-cache` and `Cache-Control: no-cache` on **every** request.
- `withHttpClient` (`ApiInternalUtils.kt:111-116`) executes `httpClient.execute(...)` once; on non-2xx it throws `HttpResponseException`, which is caught and converted to a failed `ApiResponse`. There is no retry, no `Retry-After` handling, and no stale cache in this shared layer.

**Impact:** SkyHanni always goes back to Hypixel/proxy for data instead of letting HTTP caches absorb bursts; any single transient error fails that feature's refresh. Only features that add their own retry (like Bazaar) are resilient.

**Fix:** remove blanket `no-cache`; use conditional requests (`If-None-Match` / `If-Modified-Since`) or a short freshness window per endpoint; add shared retry/backoff and stale fallback in `ApiInternalUtils`.

---

### F6 - SkyHanni: Bazaar backoff is custom, binary, and unjittered (Medium)

**Evidence**

- `src/main/java/at/hannibal2/skyhanni/data/bazaar/HypixelBazaarFetcher.kt:74`: normal refresh every 2 minutes.
- `HypixelBazaarFetcher.kt:36` / `:138-146`: first 3 failures retry after 15 seconds, then jump to **15 minutes**.
- Last good `latestProductInformation` is retained (good), and `/shupdatebazaarprices` lets the user force a refresh (good).

**Impact:** after the 4th failure, prices can stay stale for 15 minutes even if the API recovers in 30 seconds; every client retries on the same fixed schedule (no jitter).

**Fix:** exponential backoff with jitter (e.g., 15s, 30s, 1m, 2m, 5m, 15m cap), respect `Retry-After`, and show "prices from Xm ago" in the UI instead of only a chat warning.

---

### F7 - SkyHanni: Hypixel Mod API packet errors are swallowed silently (Medium)

**Evidence**

- `src/main/java/at/hannibal2/skyhanni/api/hypixelapi/HypixelEventApi.kt:39-43`:
  `try { modApi.sendPacket(packet) } catch (_: Exception) { }` with a `TODO` comment.
- Location/event handling depends on those packets; failures are invisible.

**Impact:** when Hypixel Mod API packets fail (version mismatch, server changes), location/island detection can silently go stale with no debug signal.

**Fix:** at minimum log/count failures once per unique error and expose them in the debug data collector; do not spam chat.

---

### F8 - Skyblocker: proxy usage is inconsistent across endpoints (Low/Medium)

**Evidence**

- Most Hypixel calls go through `HYPIXEL_PROXY = "https://hysky.de/api/hypixel/v2/"` (`Http.java:32`, `:175`), with player-key auth (`ApiAuthentication.java:47-116`) and cache status/age headers.
- But some endpoints call `api.hypixel.net` directly:
  - `skyblock/item/SkyblockItemData.java:30` (`resources/skyblock/items`)
  - `skyblock/profileviewer/ProfileViewerScreen.java:59` (`resources/skyblock/collections`)
  - `skyblock/profileviewer2/utils/CollectionTiers.java:105` (`resources/skyblock/collections`)
- `ApiAuthentication.java:101-116` refreshes the proxy token 5 minutes before expiry and retries failed auth after 15 minutes (or 5 minutes for profile-key fetch errors) - a solid pattern, but it only helps proxied requests.

**Impact:** behavior differs by feature: proxied requests benefit from the proxy's caching/auth, direct requests hit Hypixel/Cloudflare directly and are more exposed to IP-level blocks (like the 403 we observed).

**Fix:** route public resource endpoints through the proxy when available, or add automatic fallback between proxy and direct with a health check.

---

### What is already good (keep it)

- **Skyblocker proxy + player-key auth:** verifies the player actually holds the Minecraft profile key pair; avoids sharing a static API key. Token refresh scheduling is thoughtful.
- **Skyblocker mayor retry:** exponential backoff up to 80 minutes is the right shape (just don't stop forever).
- **SkyHanni Hypixel Mod API:** `HypixelLocationApi.kt` consumes real-time location/event packets instead of polling HTTP for location - this reduces API load.
- **SkyHanni Bazaar:** keeps last good prices and offers a manual refresh command (`/shupdatebazaarprices`).
- **SkyHanni `DisabledApi` flags:** `ApiUtils.kt` reads repo-controlled flags (`disabledBazaar`, `disableHypixelItems`, etc.) so broken upstream APIs can be disabled without a mod update.

---

## What we can ADD to improve everything

### A. `api_health.py` (included in this kit)

A dependency-free probe for the public endpoints both mods use (`items`, `collections`, `election`, `bingo`, `bazaar`, `games`, `packs`, and Skyblocker's proxy election endpoint). It reports HTTP status, latency, size, JSON validity, `success`/`cause`, `CF-Cache-Status`, `Age`, and special-cases Hypixel's 403 "temporarily blocked" page.

Run it when prices/features vanish:

```powershell
python api_health.py
python api_health.py --only items,bazaar,election
python api_health.py --json
```

What we saw from this PC on 2026-12-22: **all probed endpoints returned HTTP 403 with Hypixel's "You've been temporarily blocked!" page**, including Skyblocker's proxy election endpoint. That is a network/IP-level block (or upstream returning it through the proxy), not evidence of a specific mod bug. If `api_health.py` reports this, wait or switch networks; if it reports OK while the mod is broken, the problem is in the mod's handling/cache.

### B. Companion "API Health HUD" mod (idea, not built yet)

A tiny Fabric client mod that shows a small overlay or `/apihealth` command:

- last successful fetch time + age for items, bazaar, election, profile;
- current status (`OK`, `STALE`, `RATE-LIMITED`, `BLOCKED`, `AUTH-FAILED`);
- last error message and retry countdown;
- one-key "copy debug report" for Discord/bug reports.

This would directly answer "is it Hypixel or the mod?" without reading logs.

### C. Shared resilient HTTP layer (upstream PR target)

Design for a small `ResilientHttp` used by both mods (or separately in each):

1. **Retry policy:** retry on `IOException` (including connection reset/gzip errors), HTTP 408/425/429/500/502/503/504; do **not** retry 400/401/403/404. Exponential backoff with full jitter; honor `Retry-After`; max attempts 4-5.
2. **Single-flight:** coalesce concurrent requests for the same URL/key so opening a GUI doesn't fire 10 identical calls.
3. **Cache:** in-memory + on-disk JSON cache keyed by endpoint + query; store `etag`, `last-modified`, `fetched_at`, `body`. Use conditional requests; serve stale data immediately while refreshing in the background.
4. **Circuit breaker:** after N consecutive failures, stop hammering for a cooldown period; half-open probe; reset on success. Prevents a bad API day from causing constant retries.
5. **Fallback:** if the Skyblocker proxy fails with 5xx/403, optionally try direct `api.hypixel.net` (or vice versa), with clear logging.
6. **Observability:** counters per endpoint (success, failure, 429, stale-served, last error), exposed via debug command.

### D. Concrete feature improvements to upstream

| Priority | Where | Change |
| --- | --- | --- |
| P0 | Skyblocker `Http` | Retry/backoff around send + `readAllBytes`; stale cache fallback for item/tooltip data. |
| P0 | Skyblocker `ProfileUtils` | Keep last-known-good profile per UUID; refresh in background; serve stale on failure. |
| P0 | SkyHanni `ApiInternalUtils` | Remove blanket `no-cache`; add shared retry/backoff + stale cache. |
| P1 | SkyHanni Bazaar | Exponential backoff + jitter, `Retry-After`, display stale age. |
| P1 | Skyblocker `MayorUtils` | Replace permanent stop after 5 failures with slow probe + stale status. |
| P1 | SkyHanni `HypixelEventApi` | Log/count swallowed packet exceptions; expose in debug data. |
| P2 | Both | Add `/skyblocker apiStatus` / `/sh apiStatus` debug commands with last-good timestamps. |
| P2 | Skyblocker | Route direct `resources/skyblock/*` calls through proxy or add automatic fallback. |

### E. Mods worth adding to Agent's setup (details in MODS.md)

- **Immediate, low risk:** Mod Menu, Sodium, ImmediatelyFast, Lithium (`recommended` profile).
- **Try next, one at a time:** Bazaar Utils, SkyOcean, Aaron's Mod (`extras`).
- **Later / with caution:** Odin (beta, dungeons/Kuudra; overlaps Skyblocker), Iris Shaders (if FPS allows), FurSky Reborn resource pack.
- **Skip for now:** Firmament (no 26.2 build on Modrinth as of 2026-12-22; latest is 26.1.2), NEU (1.8.9 Forge only).

---

## Suggested next step

If Agent wants this fixed rather than just documented, the highest-leverage move is **P0**: implement retry + stale fallback in Skyblocker's `Http`/`ProfileUtils` and SkyHanni's `ApiInternalUtils`, then open focused PRs upstream with tests. A companion `api_health.py` run before/after gives concrete evidence for the PR descriptions.

---

## Sources

- Skyblocker source (reviewed commit): <https://github.com/SkyblockerMod/Skyblocker/tree/a82a6ab47ce2d773e2fc79404b54d01f7ffc2804>
  - `src/main/java/de/hysky/skyblocker/utils/Http.java`
  - `src/main/java/de/hysky/skyblocker/utils/ProfileUtils.java`
  - `src/main/java/de/hysky/skyblocker/utils/ApiUtils.java`
  - `src/main/java/de/hysky/skyblocker/utils/ApiAuthentication.java`
  - `src/main/java/de/hysky/skyblocker/utils/mayor/MayorUtils.java`
  - `src/main/java/de/hysky/skyblocker/skyblock/item/SkyblockItemData.java`
  - `src/main/java/de/hysky/skyblocker/skyblock/item/tooltip/info/DataTooltipInfo.java`
- SkyHanni source (reviewed commit): <https://github.com/SkyHanniStudios/SkyHanni/tree/5c3cc8eee4714298d330ee4c9c045a9c34b297e7>
  - `src/main/java/at/hannibal2/skyhanni/utils/api/ApiInternalUtils.kt`
  - `src/main/java/at/hannibal2/skyhanni/utils/api/ApiUtils.kt`
  - `src/main/java/at/hannibal2/skyhanni/data/bazaar/HypixelBazaarFetcher.kt`
  - `src/main/java/at/hannibal2/skyhanni/api/hypixelapi/HypixelEventApi.kt`
  - `src/main/java/at/hannibal2/skyhanni/api/hypixelapi/HypixelLocationApi.kt`
- Skyblocker issue #2570: <https://github.com/SkyblockerMod/Skyblocker/issues/2570>
- SkyHanni installation guide: <https://github.com/SkyHanniStudios/SkyHanni/blob/beta/docs/INSTALLING.md>
