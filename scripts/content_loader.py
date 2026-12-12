#!/usr/bin/env python3
"""
Shared configuration and Markdown frontmatter parser (100% Python stdlib).
Used by build_site.py, generate_pins.py, and dispatch_pin.py.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "site_config.json"
POSTS_DIR = ROOT_DIR / "content" / "posts"
ASSETS_IMAGES_DIR = ROOT_DIR / "assets" / "images"
PUBLIC_DIR = ROOT_DIR / "public"
DATA_DIR = ROOT_DIR / "data"


def load_config() -> Dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["base_url"] = cfg.get("base_url", "https://example.pages.dev").rstrip("/")
    return cfg


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def parse_frontmatter(raw_text: str) -> Tuple[Dict[str, Any], str]:
    """
    Lightweight YAML-subset frontmatter parser supporting strings, booleans,
    integers, and dash-prefixed string lists without requiring PyYAML.
    """
    text = raw_text.lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text

    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", text, re.DOTALL)
    if not match:
        return {}, text

    fm_block, body = match.group(1), match.group(2)
    meta: Dict[str, Any] = {}
    current_list_key: str | None = None

    for raw_line in fm_block.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue

        list_match = re.match(r"^\s*-\s+(.*)$", line)
        if list_match and current_list_key is not None:
            meta[current_list_key].append(_strip_quotes(list_match.group(1)))
            continue

        kv_match = re.match(r"^([A-Za-z0-9_\-]+)\s*:\s*(.*)$", line)
        if kv_match:
            key = kv_match.group(1).strip()
            val = kv_match.group(2).strip()
            if val == "":
                meta[key] = []
                current_list_key = key
            else:
                current_list_key = None
                lower = val.lower()
                if lower == "true":
                    meta[key] = True
                elif lower == "false":
                    meta[key] = False
                elif re.fullmatch(r"-?\d+", val):
                    meta[key] = int(val)
                else:
                    meta[key] = _strip_quotes(val)

    return meta, body.strip()


def load_all_posts(cfg: Dict[str, Any] | None = None) -> List[Dict[str, Any]]:
    if cfg is None:
        cfg = load_config()

    posts: List[Dict[str, Any]] = []
    if not POSTS_DIR.exists():
        return posts

    for md_path in sorted(POSTS_DIR.glob("*.md")):
        raw = md_path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        slug = meta.get("slug") or md_path.stem
        category = meta.get("category", "interior-led")
        default_boards = cfg.get("default_boards", {})
        board = meta.get("board") or default_boards.get(category, "Visual LED Design Ideas")

        pin_titles = meta.get("pin_titles") or [meta.get("title", slug)]
        if isinstance(pin_titles, str):
            pin_titles = [pin_titles]

        pin_hooks = meta.get("pin_hooks") or ["VISUAL LED GUIDE", "2026 DESIGN SPECS", "SAVE FOR LATER"]
        if isinstance(pin_hooks, str):
            pin_hooks = [pin_hooks]

        posts.append(
            {
                "source_file": str(md_path.relative_to(ROOT_DIR)),
                "title": meta.get("title", slug.replace("-", " ").title()),
                "slug": slug,
                "date": str(meta.get("date", "2026-12-12")),
                "category": category,
                "category_label": meta.get("category_label", category.replace("-", " ").title()),
                "board": board,
                "excerpt": meta.get("excerpt", ""),
                "keywords": meta.get("keywords", "visual LED design, LED lighting, Pinterest LED ideas"),
                "pin_titles": pin_titles,
                "pin_hooks": pin_hooks,
                "palette": meta.get("palette", "cyber_cyan"),
                "is_affiliate": bool(meta.get("is_affiliate", False)),
                "cta_title": meta.get("cta_title", ""),
                "cta_subtitle": meta.get("cta_subtitle", ""),
                "cta_button": meta.get("cta_button", "Explore Resource"),
                "cta_url": meta.get("cta_url", cfg.get("payhip_store_url", "#")),
                "body_md": body,
                "url": f"{cfg['base_url']}/posts/{slug}/",
            }
        )

    # Sort newest first, then by source filename
    posts.sort(key=lambda p: (p["date"], p["source_file"]), reverse=True)
    return posts
