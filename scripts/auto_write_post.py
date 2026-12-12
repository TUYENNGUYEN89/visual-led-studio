#!/usr/bin/env python3
"""
Automated Visual LED Design Article Generator (100% Python stdlib, $0/month).
Pops the next unwritten topic(s) from data/topics_queue.json and writes a complete,
SEO-optimized Markdown post into content/posts/<id>-<slug>.md.

Modes:
- gemini (automatic when GEMINI_API_KEY is set): Uses Google Gemini API Free Tier
  to author a deep, spec-driven 800-1100 word article + 3 unique CTR Pin titles/hooks.
- template (zero-API fallback): Generates a structured, specification-rich Visual LED
  guide directly from topics_queue.json + site_config.json so automation NEVER stalls.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from content_loader import DATA_DIR, POSTS_DIR, load_all_posts, load_config

QUEUE_PATH = DATA_DIR / "topics_queue.json"


def _yaml_quote(text: str) -> str:
    clean = str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").strip()
    return f'"{clean}"'


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    text = raw_text.strip()
    # Strip markdown code fences if present
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    else:
        brace_match = re.search(r"(\{.*\})", text, re.DOTALL)
        if brace_match:
            text = brace_match.group(1).strip()
    return json.loads(text)


def generate_via_gemini(topic: Dict[str, Any], api_key: str, model: str) -> Dict[str, Any]:
    """Call Google Gemini API (Free Tier) using pure stdlib urllib to author structured JSON."""
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    prompt = f"""You are a senior Visual LED Design engineer and Pinterest SEO editor writing for a Tier-1 English audience (US/UK/CA/AU).

Write a genuinely useful, concrete, non-fluffy article for this topic:
- Title: {topic['title']}
- Category: {topic['category_label']}
- Target Keywords: {topic['keywords']}
- Technical Angle to Cover: {topic['angle']}
- Affiliate / Commercial Guide: {topic['is_affiliate']}

STRICT RULES:
1. Include real, accurate technical numbers (e.g., 24V COB 480 LEDs/m, 2700K-3000K CRI 90+, IP67, 10mm aluminum diffuser, OR 4K 60fps, DXV3, HAP Alpha, #000000 deep blacks, 124 BPM sync, P2.6 pixel pitch — matching the topic).
2. Include AT LEAST ONE clean Markdown specification/comparison table (`| Column | ... |`).
3. Include a concise intro (2-3 sentences), 3-4 H2 sections (`## ...`), scannable bullet points, and a numbered "3 Costly Mistakes to Avoid" section.
4. Keep length around 650-900 words. NO generic AI cliches ("In today's fast-paced world", "delve into", "tapestry", "game-changer").
5. Provide 3 distinct, high-CTR Pinterest Pin titles (under 85 chars each) and 3 short bold Pin hook badges (2-4 words ALL CAPS each).

Respond ONLY with valid JSON matching this exact schema:
{{
  "excerpt": "One crisp 140-165 character SEO meta description summarizing the guide.",
  "pin_titles": ["Title 1", "Title 2", "Title 3"],
  "pin_hooks": ["HOOK BADGE 1", "HOOK BADGE 2", "HOOK BADGE 3"],
  "body_md": "Full Markdown body starting directly with the intro paragraph (do NOT include H1 title or YAML frontmatter)."
}}"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.65,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini returned empty candidates: {data}")
    parts = candidates[0].get("content", {}).get("parts", [])
    raw_text = "".join(p.get("text", "") for p in parts)
    parsed = _extract_json_object(raw_text)

    if not parsed.get("body_md") or not parsed.get("pin_titles"):
        raise RuntimeError("Gemini JSON missing required keys body_md or pin_titles.")
    return parsed


def generate_via_template(topic: Dict[str, Any]) -> Dict[str, Any]:
    """Zero-API structured fallback generator producing spec-rich Visual LED guides."""
    is_stage = topic["category"] in ("stage-vj", "vj-loops", "corporate-church", "architectural-led")
    kw_list = [k.strip() for k in topic["keywords"].split(",") if k.strip()]
    primary_kw = kw_list[0] if kw_list else "Visual LED Design"

    if is_stage:
        excerpt = (
            f"Engineering specs, deep-black contrast guidelines, and seamless 4K 60fps workflow for "
            f"{primary_kw}. Built for Resolume Arena, live LED walls, and stage designers."
        )
        pin_titles = [
            topic["title"][:95],
            f"{primary_kw.title()}: Pro LED Wall Contrast & 60fps Specs",
            f"Upgrade Your Stage LED Visuals — {topic['category_label']} Guide",
        ]
        pin_hooks = ["4K 60FPS LED SPECS", "DEEP BLACK CONTRAST", "STAGE DESIGN GUIDE"]
        body_md = f"""Designing high-impact visuals for **{primary_kw}** requires engineering for real LED diode behavior rather than standard computer monitors. {topic['angle']}

## Recommended LED Wall & Motion Specification Sheet

| Parameter | Live Club / Event Standard | Touring / Broadcast Pro | Why It Matters |
| :--- | :--- | :--- | :--- |
| **Resolution & Frame Rate** | 1920x1080 @ 60fps | 3840x2160 (4K) @ 60fps | Smooth live BPM speed ramps without frame stutter |
| **Playback Codec** | Resolume DXV3 | DXV3 + HAP Alpha Overlays | Hardware GPU decoding keeps CPU load minimal |
| **Black Space Ratio** | 45% – 60% pure `#000000` | 50% – 65% pure `#000000` | Physically turns LED diodes off for floating 3D depth |
| **Loop Architecture** | 8 – 10 sec seamless (120–128 BPM) | 8 – 16 beat BPM-locked | Eliminates visible cuts on continuous live sets |

## Key Design Principles for Maximum Venue Impact

- **Prioritize Strong Silhouettes Over Micro-Noise:** High-frequency particles blur across P3.9–P4.8 LED pitch; clean geometric light bars and bold silhouettes stay razor sharp from 30 meters away.
- **Keep Color Palettes Disciplined:** Restrict each visual cue to 1–2 hero accent hues against true black so stage moving-head beams and LED walls complement each other instead of washing out the room.
- **Test in a 3D Stage Preview First:** Map every loop onto a virtual LED wall mockup before showtime to verify brightness balance, lower-third framing, and edge continuity across modular panels.

## 3 Costly Mistakes to Avoid on Live LED Walls

1. **Running Heavy H.264 Files Directly in Resolume:** Compressed MP4 files hammer the CPU during multi-layer blending — always transcode live show decks to **DXV3** or **HAP**.
2. **Cranking Full-White Brightness Across 100% of the Screen:** Over-bright backgrounds blind performers, ruin venue photography, and wash out atmospheric haze beams.
3. **Stretching Standard 16:9 Clips Onto Ultra-Wide Screens:** Build dedicated 32:9 or sliced multi-totem compositions so geometric lines stay crisp and proportional."""
    else:
        excerpt = (
            f"Practical specs, spotless COB diffuser tips, and buyer-intent comparison for {primary_kw}. "
            f"Build clean architectural LED glow without harsh glare or dotted hotspots."
        )
        pin_titles = [
            topic["title"][:95],
            f"{primary_kw.title()}: Exact COB Strip, Channel & Kelvin Specs",
            f"No-Glare Architectural LED Formula — {topic['category_label']} Guide",
        ]
        pin_hooks = ["ZERO HOTSPOT SPECS", "2026 BUYER GUIDE", "ARCHITECTURAL LED"]
        body_md = f"""Achieving an editorial, designer-grade result with **{primary_kw}** comes down to light diffusion, voltage planning, and color temperature discipline. {topic['angle']}

## Quick Engineering Spec Table

| Component | Recommended Standard | Premium Upgrade | Key Benefit |
| :--- | :--- | :--- | :--- |
| **LED Ribbon** | 24V COB (480+ LEDs/m) | 24V High-CRI 95+ COB / RGBIC | Eliminates visible dotted hotspots on walls & ceilings |
| **Aluminum Profile** | Deep anodized channel + Opal lens | Trimless plaster-in / smoked black lens | Draws heat away from diodes and doubles LED lifespan |
| **Color Temperature** | 2700K – 3000K Warm White | Tunable CCT + Diffused RGBIC accent | Keeps wood, stone, and skin tones natural on camera |
| **Power & Control** | UL-listed 24V Driver (+25% headroom) | Matter / Zigbee / WLED Smart Dimmer | Flicker-free dimming and automated evening scenes |

## The 3-Layer Visual LED Room Checklist

- **Indirect Architectural Wash (60%):** Aim light *onto* drywall, fluted wood slats, or ceiling coves so you see the glow rather than the bare LED chip.
- **Functional Accent Lines (30%):** Use slim frosted aluminum profiles under stair treads, floating vanities, or shelving to carve clean depth in dark spaces.
- **Focal Hero Piece (10%):** Anchor the accent wall with one clean custom LED flex neon piece or modular geometric light layout dimmed to comfortable evening levels.

## 3 Costly Mistakes to Avoid

1. **Skipping Aluminum Diffuser Channels:** Bare adhesive strips peel off painted drywall within months and create cheap dotted reflections on glossy floors and countertops.
2. **Under-Sizing Your Power Supply:** Always calculate `Strip Length (m) x Watts/m x 1.25` to leave at least 20%–25% headroom so the power brick stays cool and silent.
3. **Mixing Conflicting Color Temperatures:** Never pair harsh 6000K cool-blue strips next to 2700K warm ceiling bulbs — unify your base white temperature first before layering accent colors."""

    return {
        "excerpt": excerpt[:165],
        "pin_titles": pin_titles,
        "pin_hooks": pin_hooks,
        "body_md": body_md,
    }


def write_markdown_post(topic: Dict[str, Any], generated: Dict[str, Any], cfg: Dict[str, Any]) -> Path:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    aff_links = cfg.get("affiliate_links", {})
    cta_url = aff_links.get(topic.get("cta_key", ""), cfg.get("payhip_store_url", "#"))
    today_str = dt.date.today().isoformat()

    pin_titles = (generated.get("pin_titles") or [topic["title"]])[:3]
    pin_hooks = (generated.get("pin_hooks") or ["VISUAL LED GUIDE", "2026 SPECS", "SAVE THIS GUIDE"])[:3]

    titles_yaml = "\n".join(f"  - {_yaml_quote(t)}" for t in pin_titles)
    hooks_yaml = "\n".join(f"  - {_yaml_quote(h)}" for h in pin_hooks)

    md_content = f"""---
title: {_yaml_quote(topic['title'])}
slug: {_yaml_quote(topic['slug'])}
date: {_yaml_quote(today_str)}
category: {_yaml_quote(topic['category'])}
category_label: {_yaml_quote(topic['category_label'])}
board: {_yaml_quote(topic['board'])}
excerpt: {_yaml_quote(generated['excerpt'])}
keywords: {_yaml_quote(topic['keywords'])}
pin_titles:
{titles_yaml}
pin_hooks:
{hooks_yaml}
palette: {_yaml_quote(topic.get('palette', 'cyber_cyan'))}
is_affiliate: {'true' if topic.get('is_affiliate') else 'false'}
cta_title: {_yaml_quote(topic.get('cta_title', ''))}
cta_subtitle: {_yaml_quote(topic.get('cta_subtitle', ''))}
cta_button: {_yaml_quote(topic.get('cta_button', 'Explore Resource'))}
cta_url: {_yaml_quote(cta_url)}
---

{generated['body_md'].strip()}
"""
    filename = f"{int(topic['id']):02d}-{topic['slug']}.md"
    out_path = POSTS_DIR / filename
    out_path.write_text(md_content, encoding="utf-8")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Auto-generate next Visual LED Design Markdown post(s) from queue.")
    parser.add_argument("--count", type=int, default=int(os.getenv("POSTS_PER_RUN", "1")))
    parser.add_argument("--mode", choices=["auto", "gemini", "template"], default=os.getenv("WRITER_MODE", "auto"))
    parser.add_argument("--model", default=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    parser.add_argument("--dry-run", action="store_true", help="Show next topic(s) without creating files.")
    args = parser.parse_args()

    if not QUEUE_PATH.exists():
        print(f"[auto_write_post] Queue file not found: {QUEUE_PATH}", file=sys.stderr)
        sys.exit(1)

    cfg = load_config()
    existing_slugs: Set[str] = {p["slug"] for p in load_all_posts(cfg)}
    queue: List[Dict[str, Any]] = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))

    pending = [t for t in queue if t["slug"] not in existing_slugs]
    if not pending:
        print("[auto_write_post] All topics in data/topics_queue.json have already been written! Add new topics to extend runway.")
        return

    selected = pending[: max(1, args.count)]
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if args.dry_run:
        print(f"[auto_write_post] DRY-RUN — {len(pending)} topics remaining. Next {len(selected)}:")
        for t in selected:
            print(f"  - #{t['id']:02d} {t['slug']} ({t['category_label']} -> {t['board']})")
        return

    for topic in selected:
        use_gemini = args.mode == "gemini" or (args.mode == "auto" and bool(api_key))
        generated: Optional[Dict[str, Any]] = None
        engine_used = "template"

        if use_gemini:
            if not api_key:
                print("[auto_write_post] --mode gemini requested but GEMINI_API_KEY is missing.", file=sys.stderr)
                sys.exit(1)
            try:
                generated = generate_via_gemini(topic, api_key, args.model)
                engine_used = f"gemini:{args.model}"
            except Exception as exc:
                print(f"[auto_write_post] Gemini call failed ({exc}); falling back to structured template mode.", file=sys.stderr)

        if generated is None:
            generated = generate_via_template(topic)
            engine_used = "template"

        out_path = write_markdown_post(topic, generated, cfg)
        print(f"[auto_write_post] Created {out_path.name} using {engine_used}")


if __name__ == "__main__":
    main()
