#!/usr/bin/env python3
"""
Zero-dependency Static Blog + Strict Pinterest RSS 2.0 + Sitemap Builder.
Runs cleanly on GitHub Actions, Cloudflare Pages, or Windows/Mac/Linux using Python 3 stdlib.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import html
import re
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List

from content_loader import PUBLIC_DIR, load_all_posts, load_config


def _base_path(cfg: Dict[str, Any]) -> str:
    """Extract optional subpath (e.g. '/visual-led-studio' for GitHub Pages project sites, '' for Cloudflare Pages)."""
    return urllib.parse.urlparse(cfg["base_url"]).path.rstrip("/")


def _inline_md(text: str) -> str:
    """Convert inline Markdown (bold, italic, inline code, links) safely to HTML."""
    escaped = html.escape(text, quote=False)
    # Inline code first
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    # Links [label](url)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^\s)]+|/[^\s)]+)\)",
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
        escaped,
    )
    # Bold **text**
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    # Italic *text*
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


def markdown_to_html(md_text: str) -> str:
    """Clean pure-Python Markdown converter supporting headings, lists, tables, blockquotes, paragraphs."""
    lines = md_text.splitlines()
    out: List[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i].rstrip()
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Headings
        h_match = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if h_match:
            level = len(h_match.group(1))
            out.append(f"<h{level}>{_inline_md(h_match.group(2))}</h{level}>")
            i += 1
            continue

        # Markdown Table
        if "|" in stripped and i + 1 < n and re.match(r"^\|?[\s:\-|]+\|?$", lines[i + 1].strip()):
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: List[List[str]] = []
            while i < n and "|" in lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            table_html = ['<div class="table-wrap"><table><thead><tr>']
            for h_cell in headers:
                table_html.append(f"<th>{_inline_md(h_cell)}</th>")
            table_html.append("</tr></thead><tbody>")
            for r in rows:
                table_html.append("<tr>")
                for cell in r:
                    table_html.append(f"<td>{_inline_md(cell)}</td>")
                table_html.append("</tr>")
            table_html.append("</tbody></table></div>")
            out.append("".join(table_html))
            continue

        # Unordered list
        if re.match(r"^[-*]\s+", stripped):
            items: List[str] = []
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*]\s+", "", lines[i].strip()))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline_md(it)}</li>" for it in items) + "</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            out.append("<ol>" + "".join(f"<li>{_inline_md(it)}</li>" for it in items) + "</ol>")
            continue

        # Blockquote
        if stripped.startswith(">"):
            quote_lines: List[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote><p>{_inline_md(' '.join(quote_lines))}</p></blockquote>")
            continue

        # Paragraph
        para_lines = [stripped]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^(#{1,4}\s|[-*]\s|\d+\.\s|>|\|)", lines[i].strip()):
            para_lines.append(lines[i].strip())
            i += 1
        out.append(f"<p>{_inline_md(' '.join(para_lines))}</p>")

    return "\n".join(out)


def _date_to_rfc822(date_str: str) -> str:
    try:
        parsed = dt.datetime.strptime(date_str[:10], "%Y-%m-%d").replace(
            hour=12, minute=0, second=0, tzinfo=dt.timezone.utc
        )
    except ValueError:
        parsed = dt.datetime.now(dt.timezone.utc)
    return email.utils.format_datetime(parsed)


def _pin_image_info(slug: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Return the public URL, file size, and MIME type for a post's primary Pin image."""
    base_url = cfg["base_url"]
    bp = _base_path(cfg)
    for ext, mime in ((".jpg", "image/jpeg"), (".png", "image/png")):
        candidate = PUBLIC_DIR / "pins" / f"{slug}-v1{ext}"
        if candidate.exists():
            return {
                "url": f"{base_url}/pins/{slug}-v1{ext}",
                "rel": f"{bp}/pins/{slug}-v1{ext}",
                "length": candidate.stat().st_size,
                "mime": mime,
                "exists": True,
            }
    # Fallback lightweight SVG card if generate_pins.py hasn't run yet
    svg_path = PUBLIC_DIR / "pins" / f"{slug}-cover.svg"
    if svg_path.exists():
        return {
            "url": f"{base_url}/pins/{slug}-cover.svg",
            "rel": f"{bp}/pins/{slug}-cover.svg",
            "length": svg_path.stat().st_size,
            "mime": "image/svg+xml",
            "exists": True,
        }
    return {
        "url": f"{base_url}/pins/{slug}-v1.jpg",
        "rel": f"{bp}/pins/{slug}-v1.jpg",
        "length": 0,
        "mime": "image/jpeg",
        "exists": False,
    }


def _ensure_fallback_svg(post: Dict[str, Any]) -> None:
    """Create a sleek dark-glow SVG preview card if Pillow pins haven't been generated yet."""
    pins_dir = PUBLIC_DIR / "pins"
    pins_dir.mkdir(parents=True, exist_ok=True)
    if (pins_dir / f"{post['slug']}-v1.jpg").exists() or (pins_dir / f"{post['slug']}-v1.png").exists():
        return

    palettes = {
        "cyber_cyan": ("#070B14", "#00F0FF", "#7B2CBF"),
        "warm_amber": ("#100C08", "#FFB703", "#FB8500"),
        "neon_magenta": ("#0D0614", "#FF2A85", "#00F0FF"),
        "bio_emerald": ("#06120D", "#00E676", "#00B4D8"),
    }
    bg, c1, c2 = palettes.get(post.get("palette", "cyber_cyan"), palettes["cyber_cyan"])
    safe_title = html.escape(post["title"][:68])
    safe_cat = html.escape(post["category_label"].upper())

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1500" viewBox="0 0 1000 1500">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{c1}" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="{c2}" stop-opacity="0.9"/>
    </linearGradient>
  </defs>
  <rect width="1000" height="1500" fill="{bg}"/>
  <rect x="44" y="44" width="912" height="1412" rx="34" fill="none" stroke="url(#g)" stroke-width="6"/>
  <rect x="90" y="130" width="820" height="580" rx="24" fill="#101828" stroke="{c1}" stroke-opacity="0.45" stroke-width="2"/>
  <line x1="140" y1="260" x2="860" y2="260" stroke="{c1}" stroke-width="8" stroke-linecap="round"/>
  <line x1="200" y1="360" x2="800" y2="360" stroke="{c2}" stroke-width="6" stroke-linecap="round"/>
  <line x1="160" y1="460" x2="840" y2="460" stroke="{c1}" stroke-width="4" stroke-opacity="0.7" stroke-linecap="round"/>
  <line x1="260" y1="560" x2="740" y2="560" stroke="{c2}" stroke-width="8" stroke-linecap="round"/>
  <rect x="90" y="790" width="320" height="54" rx="27" fill="url(#g)"/>
  <text x="250" y="826" fill="#05070D" font-family="Arial,sans-serif" font-size="24" font-weight="bold" text-anchor="middle">{safe_cat}</text>
  <foreignObject x="90" y="885" width="820" height="390">
    <div xmlns="http://www.w3.org/1999/xhtml" style="color:#F8FAFC;font-family:Arial,sans-serif;font-size:58px;font-weight:800;line-height:1.2;">{safe_title}</div>
  </foreignObject>
  <text x="500" y="1385" fill="{c1}" font-family="Arial,sans-serif" font-size="28" font-weight="bold" text-anchor="middle">READ FULL VISUAL LED GUIDE</text>
</svg>
"""
    (pins_dir / f"{post['slug']}-cover.svg").write_text(svg, encoding="utf-8")


CSS_CONTENT = """/* LuminaLED Studio — Ultra-fast, Mobile-First Dark Glow Theme (Zero External JS/Fonts) */
:root {
  --bg: #070a12;
  --surface: #0f1524;
  --surface-2: #161f33;
  --border: #22304d;
  --text: #eef2ff;
  --muted: #9aa8c7;
  --cyan: #00e5ff;
  --magenta: #ff2e93;
  --amber: #ffb703;
  --radius: 16px;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  background: radial-gradient(circle at top right, #121c36 0%, var(--bg) 55%);
  color: var(--text);
  line-height: 1.7;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--cyan); text-decoration: none; }
a:hover { text-decoration: underline; }
.container { max-width: 1060px; margin: 0 auto; padding: 0 20px; }
.narrow { max-width: 780px; }
header.site-header {
  border-bottom: 1px solid var(--border);
  background: rgba(7, 10, 18, 0.9);
  backdrop-filter: blur(8px);
  position: sticky;
  top: 0;
  z-index: 20;
}
.header-inner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 0;
}
.brand {
  font-size: 1.25rem;
  font-weight: 800;
  letter-spacing: -0.02em;
  background: linear-gradient(90deg, var(--cyan), var(--magenta));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}
nav.top-nav { display: flex; gap: 18px; font-size: 0.92rem; }
nav.top-nav a { color: var(--muted); font-weight: 600; }
nav.top-nav a:hover { color: var(--text); text-decoration: none; }
.hero {
  padding: 52px 0 36px;
  text-align: center;
}
.hero h1 {
  font-size: clamp(1.85rem, 4vw, 3rem);
  line-height: 1.15;
  margin: 0 0 14px;
}
.hero p {
  color: var(--muted);
  max-width: 680px;
  margin: 0 auto 24px;
  font-size: 1.05rem;
}
.btn {
  display: inline-block;
  padding: 12px 22px;
  border-radius: 999px;
  font-weight: 700;
  font-size: 0.95rem;
  background: linear-gradient(90deg, var(--cyan), #4f8cff);
  color: #050811;
  transition: transform 0.15s ease, opacity 0.15s ease;
}
.btn:hover { transform: translateY(-1px); opacity: 0.95; text-decoration: none; }
.btn-secondary {
  background: transparent;
  color: var(--text);
  border: 1px solid var(--border);
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
  gap: 24px;
  margin: 28px 0 48px;
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  transition: border-color 0.2s ease, transform 0.2s ease;
}
.card:hover { border-color: var(--cyan); transform: translateY(-3px); }
.card-thumb {
  width: 100%;
  aspect-ratio: 2 / 3;
  max-height: 360px;
  object-fit: cover;
  background: #0b1020;
  display: block;
}
.card-body { padding: 18px 20px 22px; display: flex; flex-direction: column; flex: 1; }
.badge {
  display: inline-block;
  align-self: flex-start;
  font-size: 0.72rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(0, 229, 255, 0.12);
  color: var(--cyan);
  margin-bottom: 10px;
}
.card h2 { font-size: 1.15rem; margin: 0 0 10px; line-height: 1.35; }
.card h2 a { color: var(--text); }
.card p { color: var(--muted); font-size: 0.92rem; margin: 0 0 16px; flex: 1; }
.card-meta { font-size: 0.8rem; color: #7b89a8; }
article.post-article { padding: 36px 0 48px; }
.post-header { margin-bottom: 24px; }
.post-header h1 { font-size: clamp(1.7rem, 3.6vw, 2.5rem); line-height: 1.2; margin: 10px 0 12px; }
.post-meta { color: var(--muted); font-size: 0.88rem; }
.disclosure-bar {
  background: rgba(255, 183, 3, 0.1);
  border: 1px solid rgba(255, 183, 3, 0.35);
  color: #fde68a;
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 0.84rem;
  margin: 18px 0;
}
.pin-showcase {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 16px;
  margin: 24px 0;
}
.pin-showcase img {
  width: 100%;
  border-radius: 12px;
  border: 1px solid var(--border);
}
.prose h2 { margin-top: 32px; font-size: 1.45rem; color: #ffffff; }
.prose h3 { margin-top: 24px; font-size: 1.15rem; color: var(--cyan); }
.prose p, .prose li { color: #d6dff5; font-size: 1.02rem; }
.prose code {
  background: var(--surface-2);
  padding: 2px 6px;
  border-radius: 6px;
  font-size: 0.9em;
  color: var(--cyan);
}
.table-wrap { overflow-x: auto; margin: 22px 0; }
table { width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 12px; overflow: hidden; }
th, td { padding: 12px 14px; border-bottom: 1px solid var(--border); text-align: left; font-size: 0.92rem; }
th { background: var(--surface-2); color: var(--cyan); font-weight: 700; }
.cta-box {
  margin: 30px 0;
  padding: 24px;
  border-radius: var(--radius);
  background: linear-gradient(135deg, rgba(0, 229, 255, 0.12), rgba(255, 46, 147, 0.12));
  border: 1px solid rgba(0, 229, 255, 0.35);
}
.cta-box h3 { margin: 0 0 8px; font-size: 1.25rem; color: #fff; }
.cta-box p { margin: 0 0 16px; color: #cbd5e1; font-size: 0.95rem; }
.related-section {
  border-top: 1px solid var(--border);
  margin-top: 44px;
  padding-top: 32px;
}
footer.site-footer {
  border-top: 1px solid var(--border);
  padding: 32px 0 48px;
  color: var(--muted);
  font-size: 0.86rem;
}
.footer-links { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 10px; }
"""


def render_layout(
    cfg: Dict[str, Any],
    title: str,
    description: str,
    canonical_url: str,
    body_html: str,
    og_image: str = "",
) -> str:
    verify_code = cfg.get("pinterest_domain_verify", "").strip()
    bp = _base_path(cfg)
    verify_meta = (
        f'<meta name="p:domain_verify" content="{html.escape(verify_code)}" />'
        if verify_code and "PASTE_YOUR" not in verify_code
        else f'<!-- Replace pinterest_domain_verify in site_config.json to claim domain on Pinterest -->\n  <meta name="p:domain_verify" content="{html.escape(verify_code)}" />'
    )
    og_img_tag = f'<meta property="og:image" content="{html.escape(og_image)}" />' if og_image else ""

    return f"""<!DOCTYPE html>
<html lang="{html.escape(cfg.get('language', 'en-US'))}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}" />
  <link rel="canonical" href="{html.escape(canonical_url)}" />
  <link rel="alternate" type="application/rss+xml" title="{html.escape(cfg['site_name'])} RSS Feed" href="{html.escape(cfg['base_url'])}/rss.xml" />
  {verify_meta}
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="{html.escape(cfg['site_name'])}" />
  <meta property="og:title" content="{html.escape(title)}" />
  <meta property="og:description" content="{html.escape(description)}" />
  <meta property="og:url" content="{html.escape(canonical_url)}" />
  {og_img_tag}
  <link rel="stylesheet" href="{bp}/assets/style.css" />
</head>
<body>
  <header class="site-header">
    <div class="container header-inner">
      <a class="brand" href="{bp}/">{html.escape(cfg['site_name'])}</a>
      <nav class="top-nav">
        <a href="{bp}/">Guides</a>
        <a href="{html.escape(cfg.get('payhip_store_url', '#'))}" target="_blank" rel="noopener">LED Packs</a>
        <a href="{html.escape(cfg.get('beehiiv_subscribe_url', '#'))}" target="_blank" rel="noopener">Free Loops</a>
        <a href="{bp}/rss.xml">RSS</a>
        <a href="{bp}/about/">About</a>
      </nav>
    </div>
  </header>
  <main>
    {body_html}
  </main>
  <footer class="site-footer">
    <div class="container">
      <div class="footer-links">
        <a href="{bp}/about/">About</a>
        <a href="{bp}/affiliate-disclosure/">Affiliate Disclosure</a>
        <a href="{bp}/privacy-policy/">Privacy Policy</a>
        <a href="{bp}/rss.xml">RSS 2.0 Feed</a>
        <a href="{bp}/sitemap.xml">Sitemap</a>
      </div>
      <p>&copy; {dt.datetime.now().year} {html.escape(cfg['site_name'])}. All visual guides &amp; specifications are independently curated.</p>
    </div>
  </footer>
</body>
</html>
"""


def build_rss(cfg: Dict[str, Any], posts: List[Dict[str, Any]]) -> str:
    """Build strict Pinterest-compatible RSS 2.0 feed with enclosures and media:content."""
    now_rfc822 = email.utils.format_datetime(dt.datetime.now(dt.timezone.utc))
    items_xml: List[str] = []

    for post in posts:
        img = _pin_image_info(post["slug"], cfg)
        pub_date = _date_to_rfc822(post["date"])
        desc_text = post["excerpt"]
        if post["is_affiliate"]:
            desc_text += " #ad #affiliate"

        enclosure_tag = (
            f'<enclosure url="{html.escape(img["url"])}" length="{img["length"]}" type="{html.escape(img["mime"])}" />'
        )
        media_tag = (
            f'<media:content url="{html.escape(img["url"])}" medium="image" type="{html.escape(img["mime"])}" width="1000" height="1500" />'
        )

        items_xml.append(
            f"""    <item>
      <title><![CDATA[{post['title']}]]></title>
      <link>{html.escape(post['url'])}</link>
      <guid isPermaLink="true">{html.escape(post['url'])}</guid>
      <pubDate>{pub_date}</pubDate>
      <category><![CDATA[{post['board']}]]></category>
      <description><![CDATA[{desc_text}]]></description>
      {enclosure_tag}
      {media_tag}
    </item>"""
        )

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">
  <channel>
    <title><![CDATA[{cfg['site_name']}]]></title>
    <link>{html.escape(cfg['base_url'])}/</link>
    <description><![CDATA[{cfg['description']}]]></description>
    <language>{html.escape(cfg.get('language', 'en-US'))}</language>
    <lastBuildDate>{now_rfc822}</lastBuildDate>
    <atom:link href="{html.escape(cfg['base_url'])}/rss.xml" rel="self" type="application/rss+xml" />
{chr(10).join(items_xml)}
  </channel>
</rss>
"""


def build_sitemap(cfg: Dict[str, Any], posts: List[Dict[str, Any]]) -> str:
    urls = [
        (f"{cfg['base_url']}/", dt.date.today().isoformat()),
        (f"{cfg['base_url']}/about/", dt.date.today().isoformat()),
        (f"{cfg['base_url']}/affiliate-disclosure/", dt.date.today().isoformat()),
        (f"{cfg['base_url']}/privacy-policy/", dt.date.today().isoformat()),
    ]
    for p in posts:
        urls.append((p["url"], p["date"]))

    entries = "\n".join(
        f"  <url><loc>{html.escape(u)}</loc><lastmod>{html.escape(d)}</lastmod></url>" for u, d in urls
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
"""


def build_site() -> None:
    cfg = load_config()
    posts = load_all_posts(cfg)

    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    (PUBLIC_DIR / "assets").mkdir(parents=True, exist_ok=True)
    (PUBLIC_DIR / "assets" / "style.css").write_text(CSS_CONTENT, encoding="utf-8")

    for post in posts:
        _ensure_fallback_svg(post)

    # 1. Home page
    bp = _base_path(cfg)
    cards_html: List[str] = []
    for post in posts:
        img = _pin_image_info(post["slug"], cfg)
        cards_html.append(
            f"""<article class="card">
  <a href="{bp}/posts/{html.escape(post['slug'])}/">
    <img class="card-thumb" src="{html.escape(img['rel'])}" alt="{html.escape(post['title'])}" loading="lazy" />
  </a>
  <div class="card-body">
    <span class="badge">{html.escape(post['category_label'])}</span>
    <h2><a href="{bp}/posts/{html.escape(post['slug'])}/">{html.escape(post['title'])}</a></h2>
    <p>{html.escape(post['excerpt'])}</p>
    <div class="card-meta">Board: {html.escape(post['board'])} &middot; {html.escape(post['date'])}</div>
  </div>
</article>"""
        )

    home_body = f"""<section class="hero container">
  <h1>{html.escape(cfg['tagline'])}</h1>
  <p>{html.escape(cfg['description'])}</p>
  <a class="btn" href="{html.escape(cfg.get('beehiiv_subscribe_url', '#'))}" target="_blank" rel="noopener">{html.escape(cfg.get('lead_magnet_cta', 'Get Free Pack'))}</a>
</section>
<section class="container">
  <div class="cta-box">
    <h3>{html.escape(cfg.get('lead_magnet_title', 'Free Visual LED Resource Pack'))}</h3>
    <p>Join our free Visual LED newsletter for weekly 4K stage loop drops, COB ceiling wiring specs, and smart RGB room palettes.</p>
    <a class="btn" href="{html.escape(cfg.get('beehiiv_subscribe_url', '#'))}" target="_blank" rel="noopener">{html.escape(cfg.get('lead_magnet_cta', 'Download Free'))}</a>
  </div>
  <div class="grid">
    {''.join(cards_html)}
  </div>
</section>"""

    (PUBLIC_DIR / "index.html").write_text(
        render_layout(cfg, f"{cfg['site_name']} — {cfg['tagline']}", cfg["description"], f"{cfg['base_url']}/", home_body),
        encoding="utf-8",
    )

    # 2. Individual Post pages (with Visual Related Posts to boost Pages/Session & future Ad RPM)
    for post in posts:
        post_dir = PUBLIC_DIR / "posts" / post["slug"]
        post_dir.mkdir(parents=True, exist_ok=True)
        img = _pin_image_info(post["slug"], cfg)
        article_html = markdown_to_html(post["body_md"])

        disclosure_html = (
            '<div class="disclosure-bar"><strong>Disclosure (#ad):</strong> Some links in this guide are affiliate links. If you purchase through them, we may earn a small commission at zero extra cost to you.</div>'
            if post["is_affiliate"]
            else ""
        )

        cta_block = ""
        if post["cta_title"]:
            cta_block = f"""<div class="cta-box">
  <h3>{html.escape(post['cta_title'])}</h3>
  <p>{html.escape(post['cta_subtitle'])}</p>
  <a class="btn" href="{html.escape(post['cta_url'])}" target="_blank" rel="noopener sponsored">{html.escape(post['cta_button'])}</a>
</div>"""

        # Visual Related Posts (counteracts Pinterest single-page bounce!)
        related = [p for p in posts if p["slug"] != post["slug"]][:3]
        related_cards = []
        for rp in related:
            rimg = _pin_image_info(rp["slug"], cfg)
            related_cards.append(
                f"""<article class="card">
  <a href="{bp}/posts/{html.escape(rp['slug'])}/">
    <img class="card-thumb" src="{html.escape(rimg['rel'])}" alt="{html.escape(rp['title'])}" loading="lazy" />
  </a>
  <div class="card-body">
    <span class="badge">{html.escape(rp['category_label'])}</span>
    <h2><a href="{bp}/posts/{html.escape(rp['slug'])}/">{html.escape(rp['title'])}</a></h2>
  </div>
</article>"""
            )

        related_html = (
            f'<section class="related-section"><h2>Explore More Visual LED Guides</h2><div class="grid">{"".join(related_cards)}</div></section>'
            if related_cards
            else ""
        )

        # Pin gallery preview on page so Pinterest users can save directly
        pin_gallery_imgs = []
        for v in range(1, int(cfg.get("pins_per_post", 3)) + 1):
            for ext in (".jpg", ".png"):
                if (PUBLIC_DIR / "pins" / f"{post['slug']}-v{v}{ext}").exists():
                    pin_gallery_imgs.append(
                        f'<img src="{bp}/pins/{html.escape(post["slug"])}-v{v}{ext}" alt="{html.escape(post["title"])} Pin {v}" loading="lazy" />'
                    )
                    break
        if not pin_gallery_imgs:
            pin_gallery_imgs.append(f'<img src="{html.escape(img["rel"])}" alt="{html.escape(post["title"])}" />')

        post_body = f"""<article class="post-article container narrow">
  <div class="post-header">
    <span class="badge">{html.escape(post['category_label'])}</span>
    <h1>{html.escape(post['title'])}</h1>
    <div class="post-meta">By {html.escape(cfg['author'])} &middot; Updated {html.escape(post['date'])} &middot; Pinterest Board: {html.escape(post['board'])}</div>
  </div>
  {disclosure_html}
  <div class="pin-showcase">{''.join(pin_gallery_imgs[:1])}</div>
  {cta_block}
  <div class="prose">
    {article_html}
  </div>
  {cta_block}
  <div class="cta-box">
    <h3>{html.escape(cfg.get('lead_magnet_title', 'Free Visual LED Downloads'))}</h3>
    <p>Grab our free starter pack of seamless LED loops &amp; interior lighting wiring specs — zero cost.</p>
    <a class="btn" href="{html.escape(cfg.get('beehiiv_subscribe_url', '#'))}" target="_blank" rel="noopener">{html.escape(cfg.get('lead_magnet_cta', 'Get Free Pack'))}</a>
  </div>
  {related_html}
</article>"""

        (post_dir / "index.html").write_text(
            render_layout(
                cfg,
                f"{post['title']} | {cfg['site_name']}",
                post["excerpt"],
                post["url"],
                post_body,
                og_image=img["url"],
            ),
            encoding="utf-8",
        )

    # 3. Required Legal/Trust Pages (Essential for AdSense, Amazon Associates, and Mediavine Journey)
    static_pages = {
        "about": (
            f"About {cfg['site_name']}",
            f"<article class='post-article container narrow prose'><h1>About {html.escape(cfg['site_name'])}</h1><p>{html.escape(cfg['description'])}</p><p>We publish independent lighting engineering guides, 4K stage LED visual resources, and clean aesthetic blueprints for designers, VJs, and modern homeowners.</p><p>Contact: <a href='mailto:{html.escape(cfg['contact_email'])}'>{html.escape(cfg['contact_email'])}</a></p></article>",
        ),
        "affiliate-disclosure": (
            f"Affiliate Disclosure | {cfg['site_name']}",
            f"<article class='post-article container narrow prose'><h1>Affiliate Disclosure</h1><p>{html.escape(cfg['site_name'])} participates in affiliate marketing programs including Amazon Associates, smart lighting partner networks (Govee, Nanoleaf), and custom LED neon sign brands. When you click affiliate links labeled with #ad or #affiliate and make a purchase, we may receive a commission at no additional cost to you.</p></article>",
        ),
        "privacy-policy": (
            f"Privacy Policy | {cfg['site_name']}",
            f"<article class='post-article container narrow prose'><h1>Privacy Policy</h1><p>{html.escape(cfg['site_name'])} respects visitor privacy. This static site does not store personal data directly. Third-party services such as newsletter opt-ins (Beehiiv), digital checkout (Payhip/Gumroad), or analytics/advertising partners operate under their own privacy policies. For privacy inquiries, email {html.escape(cfg['contact_email'])}.</p></article>",
        ),
    }
    for page_slug, (page_title, page_html) in static_pages.items():
        pdir = PUBLIC_DIR / page_slug
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "index.html").write_text(
            render_layout(cfg, page_title, cfg["description"], f"{cfg['base_url']}/{page_slug}/", page_html),
            encoding="utf-8",
        )

    # 4. RSS 2.0, Sitemap, and robots.txt
    (PUBLIC_DIR / "rss.xml").write_text(build_rss(cfg, posts), encoding="utf-8")
    (PUBLIC_DIR / "sitemap.xml").write_text(build_sitemap(cfg, posts), encoding="utf-8")
    (PUBLIC_DIR / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {cfg['base_url']}/sitemap.xml\n", encoding="utf-8"
    )

    print(f"[build_site] Built {len(posts)} posts, rss.xml, sitemap.xml, and legal pages into {PUBLIC_DIR}")


if __name__ == "__main__":
    build_site()
