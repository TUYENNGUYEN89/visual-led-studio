#!/usr/bin/env python3
"""
Zero-Waste Pinterest Automation Dispatcher (100% Python stdlib).
- Prevents duplicate posting via data/published_pins.json state ledger.
- Interleaves pins by variant wave (all v1 across posts first -> then v2 -> then v3)
  so the same blog URL is spaced naturally across days.
- Mode 1 (webhook): Pushes JSON payload to Make.com Custom Webhook (2 credits/pin, 0 polling waste,
  public on Day 1 without waiting for Pinterest API v5 Standard Access).
- Mode 2 (pinterest_api_v5): Auto-refreshes OAuth access token and publishes directly via
  POST https://api.pinterest.com/v5/pins (unlimited $0 forever after Standard Access approval).
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Set

from content_loader import DATA_DIR, PUBLIC_DIR

LEDGER_PATH = DATA_DIR / "published_pins.json"
MANIFEST_PATH = PUBLIC_DIR / "pins_manifest.json"


def load_ledger() -> Dict[str, Any]:
    if not LEDGER_PATH.exists():
        return {"published": []}
    return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))


def save_ledger(ledger: Dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def select_next_pins(manifest: List[Dict[str, Any]], published_keys: Set[str], max_pins: int) -> List[Dict[str, Any]]:
    """
    Interleave unpublished pins by variant wave first (v1 -> v2 -> v3) so we never
    spam multiple pins for the exact same URL back-to-back.
    """
    pending = [item for item in manifest if item["pin_key"] not in published_keys]
    pending.sort(key=lambda x: (int(x.get("variant", 1)), x.get("date", ""), x.get("slug", "")))
    return pending[:max_pins]


def post_json(url: str, payload: Dict[str, Any], headers: Dict[str, str] | None = None) -> Dict[str, Any]:
    req_headers = {"Content-Type": "application/json", "User-Agent": "LuminaLED-PinDispatcher/1.0"}
    if headers:
        req_headers.update(headers)
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8", errors="replace").strip()
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"raw_response": raw}
        return {"http_status": resp.status, "body": parsed}


def refresh_pinterest_access_token() -> str:
    """Exchange PINTEREST_REFRESH_TOKEN for a fresh OAuth access token via API v5."""
    direct_token = os.getenv("PINTEREST_ACCESS_TOKEN", "").strip()
    refresh_token = os.getenv("PINTEREST_REFRESH_TOKEN", "").strip()
    client_id = os.getenv("PINTEREST_CLIENT_ID", "").strip()
    client_secret = os.getenv("PINTEREST_CLIENT_SECRET", "").strip()

    if refresh_token and client_id and client_secret:
        auth_raw = f"{client_id}:{client_secret}".encode("utf-8")
        basic_b64 = base64.b64encode(auth_raw).decode("ascii")
        form_data = urllib.parse.urlencode(
            {"grant_type": "refresh_token", "refresh_token": refresh_token}
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.pinterest.com/v5/oauth/token",
            data=form_data,
            headers={
                "Authorization": f"Basic {basic_b64}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            token = data.get("access_token", "")
            if not token:
                raise RuntimeError(f"OAuth token refresh returned no access_token: {data}")
            return token

    if direct_token:
        return direct_token

    raise RuntimeError(
        "Missing Pinterest API credentials. Set PINTEREST_REFRESH_TOKEN + PINTEREST_CLIENT_ID + "
        "PINTEREST_CLIENT_SECRET (recommended), or PINTEREST_ACCESS_TOKEN."
    )


def dispatch_via_webhook(pin: Dict[str, Any], webhook_url: str) -> Dict[str, Any]:
    payload = {
        "pin_key": pin["pin_key"],
        "title": pin["title"],
        "description": pin["description"],
        "link": pin["link"],
        "image_url": pin["image_url"],
        "board_name": pin["board_name"],
        "board_id": pin.get("board_id", ""),
        "category": pin["category"],
        "is_affiliate": pin["is_affiliate"],
        "variant": pin["variant"],
    }
    return post_json(webhook_url, payload)


def dispatch_via_pinterest_api_v5(pin: Dict[str, Any], access_token: str) -> Dict[str, Any]:
    board_id = pin.get("board_id") or os.getenv("PINTEREST_DEFAULT_BOARD_ID", "").strip()
    if not board_id:
        raise RuntimeError(
            f"No board_id configured for board '{pin['board_name']}'. "
            "Fill board_ids in site_config.json or set PINTEREST_DEFAULT_BOARD_ID."
        )

    api_env = os.getenv("PINTEREST_API_ENV", "production").strip().lower()
    base = "https://api-sandbox.pinterest.com/v5" if api_env == "sandbox" else "https://api.pinterest.com/v5"
    payload = {
        "board_id": board_id,
        "title": pin["title"][:100],
        "description": pin["description"][:500],
        "link": pin["link"],
        "media_source": {
            "source_type": "image_url",
            "url": pin["image_url"],
        },
    }
    return post_json(
        f"{base}/pins",
        payload,
        headers={"Authorization": f"Bearer {access_token}"},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Dispatch unpublished Pinterest pins via Make Webhook or API v5.")
    parser.add_argument("--mode", choices=["webhook", "pinterest_api_v5"], default=os.getenv("DISPATCH_MODE", "webhook"))
    parser.add_argument("--max-pins", type=int, default=int(os.getenv("MAX_PINS_PER_RUN", "1")))
    parser.add_argument("--dry-run", action="store_true", help="Print selected pins without sending or mutating ledger.")
    args = parser.parse_args()

    if not MANIFEST_PATH.exists():
        print(f"[dispatch_pin] Manifest not found at {MANIFEST_PATH}. Run generate_pins.py first.", file=sys.stderr)
        sys.exit(1)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    ledger = load_ledger()
    published_keys = {entry["pin_key"] for entry in ledger.get("published", [])}

    queue = select_next_pins(manifest, published_keys, max_pins=max(1, args.max_pins))
    if not queue:
        print("[dispatch_pin] All pins in manifest have already been published. Add new posts to content/posts/.")
        return

    if args.dry_run:
        print(f"[dispatch_pin] DRY-RUN ({args.mode}) — would dispatch {len(queue)} pin(s):")
        for item in queue:
            print(json.dumps(item, indent=2, ensure_ascii=False))
        return

    webhook_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
    access_token = ""

    if args.mode == "webhook":
        if not webhook_url:
            print(
                "[dispatch_pin] MAKE_WEBHOOK_URL is not set. Skipping live dispatch (no error). "
                "Add MAKE_WEBHOOK_URL in GitHub Repository Secrets to enable live auto-pinning."
            )
            return
    else:
        access_token = refresh_pinterest_access_token()

    dispatched = 0
    for pin in queue:
        try:
            if args.mode == "webhook":
                result = dispatch_via_webhook(pin, webhook_url)
            else:
                result = dispatch_via_pinterest_api_v5(pin, access_token)

            ledger.setdefault("published", []).append(
                {
                    "pin_key": pin["pin_key"],
                    "slug": pin["slug"],
                    "variant": pin["variant"],
                    "board_name": pin["board_name"],
                    "mode": args.mode,
                    "published_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "http_status": result["http_status"],
                }
            )
            save_ledger(ledger)
            dispatched += 1
            print(f"[dispatch_pin] Published {pin['pin_key']} via {args.mode} (HTTP {result['http_status']})")
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            print(f"[dispatch_pin] HTTP error {exc.code} for {pin['pin_key']}: {err_body}", file=sys.stderr)
            sys.exit(1)
        except Exception as exc:
            print(f"[dispatch_pin] Failed for {pin['pin_key']}: {exc}", file=sys.stderr)
            sys.exit(1)

    print(f"[dispatch_pin] Done. Dispatched {dispatched} pin(s).")


if __name__ == "__main__":
    main()
