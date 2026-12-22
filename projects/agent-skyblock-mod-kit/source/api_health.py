#!/usr/bin/env python3
"""Probe the public Hypixel SkyBlock API endpoints used by Skyblocker and SkyHanni.

No API key is needed for these public endpoints. Useful for answering:
"Is Hypixel's API actually broken right now, or is it my network / the mod?"

Usage:
    python api_health.py
    python api_health.py --json
    python api_health.py --only items,bazaar,election
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

USER_AGENT = "For-Agent-By-Snakes-APIHealth/1.0 (https://github.com/BountyHunterCrypto/For-Agent-By-Snakes)"

ENDPOINTS: list[tuple[str, str]] = [
    ("items", "https://api.hypixel.net/v2/resources/skyblock/items"),
    ("collections", "https://api.hypixel.net/v2/resources/skyblock/collections"),
    ("election", "https://api.hypixel.net/v2/resources/skyblock/election"),
    ("bingo", "https://api.hypixel.net/v2/resources/skyblock/bingo"),
    ("bazaar", "https://api.hypixel.net/v2/skyblock/bazaar"),
    ("games", "https://api.hypixel.net/v2/resources/games"),
    ("packs", "https://api.hypixel.net/v2/resources/packs"),
    ("skyblocker-proxy-election", "https://hysky.de/api/skyblock/election"),
]


def probe(name: str, url: str, timeout: float = 20.0) -> dict:
    started = time.perf_counter()
    result: dict = {
        "name": name,
        "url": url,
        "http_status": None,
        "ok": False,
        "latency_ms": None,
        "bytes": 0,
        "json": False,
        "api_success": None,
        "api_cause": None,
        "error": None,
        "headers": {},
    }
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(5 * 1024 * 1024)
            result["http_status"] = response.status
            result["bytes"] = len(body)
            result["headers"] = {
                "Age": response.headers.get("Age"),
                "CF-Cache-Status": response.headers.get("CF-Cache-Status"),
                "Cache-Control": response.headers.get("Cache-Control"),
                "Retry-After": response.headers.get("Retry-After"),
                "ETag": response.headers.get("ETag"),
                "Last-Modified": response.headers.get("Last-Modified"),
                "Content-Type": response.headers.get("Content-Type"),
            }
            try:
                payload = json.loads(body.decode("utf-8"))
                result["json"] = True
                if isinstance(payload, dict):
                    if "success" in payload:
                        result["api_success"] = bool(payload.get("success"))
                    if payload.get("cause"):
                        result["api_cause"] = str(payload.get("cause"))[:160]
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                result["error"] = f"invalid JSON: {exc}"
            result["ok"] = result["http_status"] == 200 and result["json"] and result["api_success"] is not False
    except urllib.error.HTTPError as exc:
        result["http_status"] = exc.code
        result["error"] = f"HTTP {exc.code}"
        try:
            body_text = exc.read(65536).decode("utf-8", "ignore").lower()
            if "temporarily blocked" in body_text:
                result["error"] = f"HTTP {exc.code} - Hypixel temporarily blocked this IP"
            elif "just a moment" in body_text or "cloudflare" in body_text:
                result["error"] = f"HTTP {exc.code} - Cloudflare challenge/block"
        except Exception:
            pass
        result["headers"] = {
            "Age": exc.headers.get("Age") if exc.headers else None,
            "CF-Cache-Status": exc.headers.get("CF-Cache-Status") if exc.headers else None,
            "Cache-Control": exc.headers.get("Cache-Control") if exc.headers else None,
            "Retry-After": exc.headers.get("Retry-After") if exc.headers else None,
            "ETag": None,
            "Last-Modified": None,
            "Content-Type": None,
        }
    except urllib.error.URLError as exc:
        result["error"] = f"connection error: {exc.reason}"
    except TimeoutError:
        result["error"] = "timed out"
    except Exception as exc:  # keep probing other endpoints
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def print_table(results: list[dict]) -> None:
    print(f"{'Endpoint':<26} {'HTTP':<6} {'Latency':>9} {'Size':>10} {'JSON':<5} {'success':<8} {'Cache':<8} {'Age':>5}  Error")
    print("-" * 110)
    for r in results:
        headers = r.get("headers") or {}
        cache = headers.get("CF-Cache-Status") or "-"
        age = headers.get("Age")
        age_text = str(age) if age not in (None, "") else "-"
        success = "n/a" if r["api_success"] is None else str(r["api_success"]).lower()
        http = str(r["http_status"]) if r["http_status"] is not None else "-"
        print(
            f"{r['name']:<26} {http:<6} {str(r['latency_ms']) + ' ms':>9} {format_size(r['bytes']):>10} "
            f"{str(r['json']).lower():<5} {success:<8} {cache:<8} {age_text:>5}  {r['error'] or ''}"
        )
        if r.get("api_cause"):
            print(f"{'':<26} cause: {r['api_cause']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Probe public Hypixel SkyBlock API endpoints.")
    parser.add_argument("--only", default="", help="Comma-separated endpoint names (default: all).")
    parser.add_argument("--timeout", type=float, default=20.0, help="Per-endpoint timeout in seconds (default 20).")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON instead of a table.")
    args = parser.parse_args(argv)

    wanted = [name.strip() for name in args.only.split(",") if name.strip()]
    endpoints = ENDPOINTS
    if wanted:
        known = {name for name, _ in ENDPOINTS}
        unknown = [name for name in wanted if name not in known]
        if unknown:
            print(f"error: unknown endpoint(s): {', '.join(unknown)}. Known: {', '.join(sorted(known))}", file=sys.stderr)
            return 2
        endpoints = [(name, url) for name, url in ENDPOINTS if name in wanted]

    results = [probe(name, url, timeout=args.timeout) for name, url in endpoints]
    checked_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    payload = {"checked_at": checked_at, "results": results}

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Hypixel SkyBlock API health check - {checked_at}")
        print_table(results)
        failed = [r["name"] for r in results if not r["ok"]]
        print()
        if failed:
            print(f"FAIL: {len(failed)}/{len(results)} endpoint(s) not healthy: {', '.join(failed)}")
        else:
            print(f"OK: all {len(results)} endpoints returned HTTP 200 with usable JSON.")
        print("Note: Skyblocker's authenticated proxy endpoints need a Minecraft player key and are not probed here.")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
