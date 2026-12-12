#!/usr/bin/env python3
"""
Automated 1000x1500 (2:3) Vertical Pinterest Pin Generator + Manifest Builder.
- Produces 3 distinct visual layout variants per post (anti-duplicate spam protection).
- Blends custom 3D Blender/LED photos from assets/images/<slug>.(jpg|png|webp) if present,
  or renders clean dark-architecture procedural LED light-bar graphics.
- Strips all EXIF/C2PA metadata cleanly on export.
- Emits public/pins_manifest.json used by scripts/dispatch_pin.py.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from content_loader import ASSETS_IMAGES_DIR, PUBLIC_DIR, ROOT_DIR, load_all_posts, load_config

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

PIN_WIDTH = 1000
PIN_HEIGHT = 1500

PALETTES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "cyber_cyan": {
        "bg": (7, 11, 22),
        "panel": (14, 22, 40),
        "primary": (0, 235, 255),
        "secondary": (157, 78, 221),
        "text": (245, 248, 255),
        "muted": (172, 186, 214),
    },
    "warm_amber": {
        "bg": (15, 11, 8),
        "panel": (28, 21, 16),
        "primary": (255, 188, 46),
        "secondary": (251, 120, 30),
        "text": (255, 250, 240),
        "muted": (214, 194, 168),
    },
    "neon_magenta": {
        "bg": (14, 7, 22),
        "panel": (26, 14, 42),
        "primary": (255, 42, 138),
        "secondary": (0, 229, 255),
        "text": (250, 245, 255),
        "muted": (196, 178, 218),
    },
    "bio_emerald": {
        "bg": (6, 18, 14),
        "panel": (12, 32, 24),
        "primary": (0, 230, 118),
        "secondary": (0, 180, 216),
        "text": (242, 255, 248),
        "muted": (166, 206, 188),
    },
}

TEMPLATES = ("neon_frame", "split_editorial", "center_spotlight")


def find_font(size: int, bold: bool = True) -> Any:
    """Resolve clean cross-platform sans-serif TTF fonts (GitHub Ubuntu, Windows, macOS, custom)."""
    custom_dir = ROOT_DIR / "assets" / "fonts"
    candidates: List[Path] = []
    if custom_dir.exists():
        candidates.extend(sorted(custom_dir.glob("*.ttf")))

    if bold:
        candidates.extend(
            [
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
                Path("/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"),
                Path("C:/Windows/Fonts/arialbd.ttf"),
                Path("C:/Windows/Fonts/segoeuib.ttf"),
                Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
            ]
        )
    else:
        candidates.extend(
            [
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
                Path("C:/Windows/Fonts/arial.ttf"),
                Path("C:/Windows/Fonts/segoeui.ttf"),
                Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            ]
        )

    for path in candidates:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap_text(draw: Any, text: str, font: Any, max_width: int, max_lines: int = 4) -> List[str]:
    words = text.strip().split()
    if not words:
        return []
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
            if len(lines) >= max_lines - 1:
                break
    remaining_idx = sum(len(line.split()) for line in lines)
    tail = " ".join(words[remaining_idx:])
    if tail:
        # Truncate tail cleanly if it exceeds max_width
        while True:
            bbox = draw.textbbox((0, 0), tail, font=font)
            if (bbox[2] - bbox[0]) <= max_width or len(tail) <= 8:
                break
            tail = tail[:-4].rstrip() + "..."
        lines.append(tail)
    return lines[:max_lines]


def find_custom_photo(slug: str) -> Optional[Path]:
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        p = ASSETS_IMAGES_DIR / f"{slug}{ext}"
        if p.exists():
            return p
    return None


def render_procedural_led_scene(
    width: int, height: int, palette: Dict[str, Tuple[int, int, int]], seed_str: str
) -> Any:
    """
    Generate a clean dark-architecture glowing LED visual canvas (perspective light bars,
    stage wall ribs, and diffused ambient bloom) when no custom photo is supplied.
    """
    rng = random.Random(seed_str)
    base = Image.new("RGB", (width, height), palette["bg"])
    glow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)

    p_col = palette["primary"]
    s_col = palette["secondary"]

    # Subtle architectural ceiling/wall grid
    step = 80
    for x in range(0, width, step):
        gdraw.line([(x, 0), (x, height)], fill=(*p_col, 22), width=1)
    for y in range(0, height, step):
        gdraw.line([(0, y), (width, y)], fill=(*s_col, 18), width=1)

    # Perspective LED stage/corridor frames
    cx, cy = width // 2, int(height * 0.46)
    for idx in range(1, 8):
        scale = idx / 7.2
        rx = int(width * 0.47 * scale)
        ry = int(height * 0.44 * scale)
        color = p_col if idx % 2 == 1 else s_col
        alpha = int(190 - idx * 14)
        gdraw.rounded_rectangle(
            [cx - rx, cy - ry, cx + rx, cy + ry],
            radius=28,
            outline=(*color, max(alpha, 50)),
            width=max(3, 11 - idx),
        )

    # Floating horizontal LED light bars
    for bar_idx in range(4):
        by = int(height * (0.20 + bar_idx * 0.19))
        margin = rng.randint(90, 210)
        color = p_col if bar_idx % 2 == 0 else s_col
        gdraw.line([(margin, by), (width - margin, by)], fill=(*color, 220), width=12)

    # Create bloom blur + crisp core overlay
    blurred = glow_layer.filter(ImageFilter.GaussianBlur(radius=24))
    soft_bloom = glow_layer.filter(ImageFilter.GaussianBlur(radius=8))

    out = base.convert("RGBA")
    out = Image.alpha_composite(out, blurred)
    out = Image.alpha_composite(out, soft_bloom)
    out = Image.alpha_composite(out, glow_layer)
    return out.convert("RGB")


def load_or_render_visual(
    width: int, height: int, post: Dict[str, Any], palette: Dict[str, Tuple[int, int, int]], variant_idx: int
) -> Any:
    photo_path = find_custom_photo(post["slug"])
    if photo_path is not None:
        img = Image.open(photo_path).convert("RGB")
        # Slight crop offset per variant so each pin looks fresh
        centering = [(0.5, 0.5), (0.5, 0.35), (0.5, 0.65)][variant_idx % 3]
        fitted = ImageOps.fit(img, (width, height), method=Image.Resampling.LANCZOS, centering=centering)
        return ImageEnhance.Contrast(fitted).enhance(1.08)
    return render_procedural_led_scene(width, height, palette, f"{post['slug']}-v{variant_idx}")


def draw_pill(
    draw: Any,
    center_x: int,
    y: int,
    text: str,
    font: Any,
    fill: Tuple[int, int, int],
    text_color: Tuple[int, int, int],
    pad_x: int = 34,
    pad_y: int = 16,
) -> int:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x0 = center_x - (tw // 2) - pad_x
    x1 = center_x + (tw // 2) + pad_x
    y1 = y + th + pad_y * 2
    draw.rounded_rectangle([x0, y, x1, y1], radius=(y1 - y) // 2, fill=fill)
    draw.text((center_x - tw // 2, y + pad_y - bbox[1]), text, font=font, fill=text_color)
    return y1


def render_pin_variant(
    post: Dict[str, Any],
    cfg: Dict[str, Any],
    variant_idx: int,
    pin_title: str,
    pin_hook: str,
    template_name: str,
) -> Any:
    palette = PALETTES.get(post.get("palette", "cyber_cyan"), PALETTES["cyber_cyan"])
    brand_label = cfg.get("site_name", "LUMINALED STUDIO").upper()

    font_hook = find_font(28, bold=True)
    font_title = find_font(60, bold=True)
    font_sub = find_font(30, bold=False)
    font_footer = find_font(26, bold=True)

    if template_name == "neon_frame":
        canvas = Image.new("RGB", (PIN_WIDTH, PIN_HEIGHT), palette["bg"])
        visual = load_or_render_visual(860, 680, post, palette, variant_idx)
        canvas.paste(visual, (70, 95))

        draw = ImageDraw.Draw(canvas)
        # Outer LED frame
        draw.rounded_rectangle([34, 34, PIN_WIDTH - 34, PIN_HEIGHT - 34], radius=36, outline=palette["primary"], width=5)
        draw.rounded_rectangle([70, 95, 930, 775], radius=16, outline=palette["secondary"], width=4)

        # Hook pill
        y_after_pill = draw_pill(
            draw, PIN_WIDTH // 2, 825, pin_hook.upper(), font_hook, palette["primary"], (8, 12, 22)
        )

        # Headline
        lines = wrap_text(draw, pin_title, font_title, max_width=840, max_lines=4)
        cur_y = y_after_pill + 42
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font_title)
            lw = bbox[2] - bbox[0]
            draw.text(((PIN_WIDTH - lw) // 2, cur_y), line, font=font_title, fill=palette["text"])
            cur_y += 78

        # Bottom CTA bar (centered safely above Pinterest bottom UI overlays)
        draw.rounded_rectangle([140, 1300, 860, 1375], radius=38, fill=palette["panel"], outline=palette["primary"], width=2)
        footer_text = f"FULL SPECS & GUIDE  •  {brand_label}"
        fb = draw.textbbox((0, 0), footer_text, font=font_footer)
        draw.text(((PIN_WIDTH - (fb[2] - fb[0])) // 2, 1323), footer_text, font=font_footer, fill=palette["primary"])
        return canvas

    if template_name == "split_editorial":
        canvas = Image.new("RGB", (PIN_WIDTH, PIN_HEIGHT), palette["panel"])
        visual = load_or_render_visual(PIN_WIDTH, 880, post, palette, variant_idx)
        canvas.paste(visual, (0, 0))

        draw = ImageDraw.Draw(canvas)
        # Glowing divider strip
        draw.rectangle([0, 874, PIN_WIDTH, 886], fill=palette["primary"])

        # Top corner badge
        draw_pill(draw, 225, 48, post["category_label"].upper(), font_hook, palette["bg"], palette["primary"], pad_x=28, pad_y=14)

        # Editorial lower half
        hook_text = pin_hook.upper()
        draw.text((76, 926), hook_text, font=font_hook, fill=palette["primary"])

        lines = wrap_text(draw, pin_title, font_title, max_width=848, max_lines=4)
        cur_y = 978
        for line in lines:
            draw.text((76, cur_y), line, font=font_title, fill=palette["text"])
            cur_y += 78

        draw.line([(76, 1320), (924, 1320)], fill=palette["secondary"], width=3)
        draw.text((76, 1345), brand_label, font=font_footer, fill=palette["muted"])
        cta_lbl = "TAP TO EXPLORE →"
        cb = draw.textbbox((0, 0), cta_lbl, font=font_footer)
        draw.text((924 - (cb[2] - cb[0]), 1345), cta_lbl, font=font_footer, fill=palette["primary"])
        return canvas

    # Template 3: center_spotlight (Full-bleed darkened backdrop + central glowing glass card)
    backdrop = load_or_render_visual(PIN_WIDTH, PIN_HEIGHT, post, palette, variant_idx)
    backdrop = ImageEnhance.Brightness(backdrop).enhance(0.55).convert("RGBA")

    overlay = Image.new("RGBA", (PIN_WIDTH, PIN_HEIGHT), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    # Frosted dark center card
    odraw.rounded_rectangle(
        [74, 340, PIN_WIDTH - 74, 1180],
        radius=36,
        fill=(*palette["bg"], 226),
        outline=(*palette["primary"], 230),
        width=5,
    )
    # Top & bottom LED glow bars inside card
    odraw.rounded_rectangle([240, 382, PIN_WIDTH - 240, 394], radius=6, fill=(*palette["secondary"], 255))
    odraw.rounded_rectangle([240, 1126, PIN_WIDTH - 240, 1138], radius=6, fill=(*palette["primary"], 255))

    canvas = Image.alpha_composite(backdrop, overlay).convert("RGB")
    draw = ImageDraw.Draw(canvas)

    y_after = draw_pill(draw, PIN_WIDTH // 2, 438, pin_hook.upper(), font_hook, palette["secondary"], (255, 255, 255))
    lines = wrap_text(draw, pin_title, font_title, max_width=770, max_lines=4)
    cur_y = y_after + 46
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font_title)
        lw = bbox[2] - bbox[0]
        draw.text(((PIN_WIDTH - lw) // 2, cur_y), line, font=font_title, fill=palette["text"])
        cur_y += 80

    sub_text = post["board"]
    sb = draw.textbbox((0, 0), sub_text, font=font_sub)
    draw.text(((PIN_WIDTH - (sb[2] - sb[0])) // 2, 1020), sub_text, font=font_sub, fill=palette["muted"])

    fb = draw.textbbox((0, 0), brand_label, font=font_footer)
    draw.text(((PIN_WIDTH - (fb[2] - fb[0])) // 2, 1320), brand_label, font=font_footer, fill=palette["text"])
    return canvas


def build_pin_description(post: Dict[str, Any], variant_idx: int) -> str:
    kw_list = [k.strip() for k in post["keywords"].split(",") if k.strip()]
    hashtags = " ".join("#" + "".join(ch for ch in kw.title() if ch.isalnum()) for kw in kw_list[:4])
    lead_ins = [
        post["excerpt"],
        f"Save this Visual LED guide for your next project! {post['excerpt']}",
        f"Step-by-step lighting & visual specs: {post['excerpt']}",
    ]
    desc = lead_ins[variant_idx % len(lead_ins)].strip()
    if post["is_affiliate"]:
        desc += " #ad #affiliate"
    if hashtags:
        desc += f" {hashtags}"
    return desc[:495]


def generate_all_pins(manifest_only: bool = False) -> None:
    cfg = load_config()
    posts = load_all_posts(cfg)
    pins_per_post = max(1, min(3, int(cfg.get("pins_per_post", 3))))
    board_ids = cfg.get("board_ids", {})

    pins_dir = PUBLIC_DIR / "pins"
    pins_dir.mkdir(parents=True, exist_ok=True)

    if not manifest_only and not HAS_PILLOW:
        print(
            "[generate_pins] Pillow is not installed locally. Run `pip install -r requirements.txt` "
            "to render 1000x1500 JPG pins, or re-run with `--manifest-only` for dry-run testing.",
            file=sys.stderr,
        )
        sys.exit(1)

    manifest: List[Dict[str, Any]] = []
    generated_count = 0

    for post in posts:
        titles = post["pin_titles"]
        hooks = post["pin_hooks"]

        for v_idx in range(pins_per_post):
            variant_num = v_idx + 1
            template_name = TEMPLATES[v_idx % len(TEMPLATES)]
            pin_title = titles[v_idx % len(titles)][:100]
            pin_hook = hooks[v_idx % len(hooks)]
            filename = f"{post['slug']}-v{variant_num}.jpg"
            out_path = pins_dir / filename

            if not manifest_only:
                img = render_pin_variant(post, cfg, v_idx, pin_title, pin_hook, template_name)
                # Export clean JPEG with zero EXIF / C2PA metadata
                img.save(out_path, format="JPEG", quality=92, optimize=True, progressive=True)
                generated_count += 1

            manifest.append(
                {
                    "pin_key": f"{post['slug']}::v{variant_num}",
                    "slug": post["slug"],
                    "variant": variant_num,
                    "template": template_name,
                    "title": pin_title,
                    "description": build_pin_description(post, v_idx),
                    "link": post["url"],
                    "image_url": f"{cfg['base_url']}/pins/{filename}",
                    "board_name": post["board"],
                    "board_id": board_ids.get(post["board"], ""),
                    "category": post["category"],
                    "is_affiliate": post["is_affiliate"],
                    "date": post["date"],
                }
            )

    manifest_path = PUBLIC_DIR / "pins_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    mode_lbl = "manifest-only" if manifest_only else f"rendered {generated_count} JPGs (1000x1500)"
    print(f"[generate_pins] Completed ({mode_lbl}); wrote {len(manifest)} entries to {manifest_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate 1000x1500 vertical Pinterest pins and manifest.")
    parser.add_argument(
        "--manifest-only",
        action="store_true",
        help="Write public/pins_manifest.json without rendering Pillow images (useful for dry-run checks).",
    )
    args = parser.parse_args()
    generate_all_pins(manifest_only=args.manifest_only)
