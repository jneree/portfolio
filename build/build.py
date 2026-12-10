"""Builds julneree.com: optimises images and videos, then writes index.html and the article pages.

    python build/build.py            # build everything (processed media are cached)
    python build/build.py --force    # re-encode all media

Needs Pillow, pillow-heif and ffmpeg. Originals stay outside the repo (see ROOTS);
once a file is processed its output and dimensions are cached in build/manifest.json,
so the site can be rebuilt without the originals as long as the outputs exist.
"""
import hashlib
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # only needed for the two .HEIC files
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import content as C  # noqa: E402

BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parent
DL = Path.home() / "Downloads"
ROOTS = {
    "Ryder": DL / "julneree.com images" / "Ryder",
    "Soundbrenner": DL / "julneree.com images" / "Soundbrenner",
    "Transcelestial": DL / "julneree.com images" / "Transcelestial",
    "c2m": DL / "julneree-concept-to-manufacturing" / "videos",
    "larkin": BUILD / "sources" / "larkin",
    "writing": BUILD / "sources" / "writing",
    "me": BUILD / "sources" / "me",
    "dl": DL,
}
IMG = ROOT / "img"
VID = ROOT / "video"
MANIFEST = BUILD / "manifest.json"
WIDTHS = [640, 1280, 2048]
FORCE = "--force" in sys.argv

manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
used = set()


def esc(s):
    return html.escape(s or "", quote=True)


def resolve(src):
    head, _, rest = src.partition("/")
    return ROOTS[head] / rest


def slugify(src):
    head, _, rest = src.partition("/")
    stem = Path(rest).stem.lower()
    stem = re.sub(r"[^a-z0-9]+", "-", stem).strip("-")
    stem = re.sub(r"-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "", stem)
    stem = re.sub(r"screenshot-(\d{4}-\d{2}-\d{2})-at-", r"\1-", stem)
    parent = Path(rest).parent.as_posix()
    parent = "" if parent == "." else re.sub(r"[^a-z0-9]+", "-", parent.lower()) + "-"
    return f"{head.lower()}-{parent}{stem[:48]}".strip("-")


# ---------------------------------------------------------------- media


def save_widths(im, slug):
    w, h = im.size
    widths = [x for x in WIDTHS if x < w] + [min(w, WIDTHS[-1])]
    widths = sorted(set(widths))
    for W in widths:
        out = IMG / f"{slug}-{W}.webp"
        if out.exists() and not FORCE:
            continue
        r = im if W == w else im.resize((W, round(h * W / w)), Image.LANCZOS)
        r.save(out, "WEBP", quality=78, method=5)
    return widths


def process_image(src, crop=None):
    slug = slugify(src) + ("-crop" if crop else "")
    m = manifest.get(slug)
    if m and not FORCE and all((IMG / f"{slug}-{W}.webp").exists() for W in m["widths"]):
        return m
    path = resolve(src)
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    if crop:
        im = im.crop(crop)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    widths = save_widths(im, slug)
    m = {"slug": slug, "kind": "img", "w": im.size[0], "h": im.size[1], "widths": widths}
    manifest[slug] = m
    print("img", slug, im.size)
    return m


def process_video(src, start=0, dur=None):
    slug = slugify(src)
    if start or dur:
        slug += f"-{int(start)}-{int(dur or 0)}"
    out = VID / f"{slug}.mp4"
    m = manifest.get(slug)
    if m and not FORCE and out.exists() and all((IMG / f"{slug}-{W}.webp").exists() for W in m["widths"]):
        return m
    path = resolve(src)
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if start:
        cmd += ["-ss", str(start)]
    cmd += ["-i", str(path)]
    if dur:
        cmd += ["-t", str(dur)]
    vf = ("scale='min(1280,iw)':'min(1280,ih)':force_original_aspect_ratio=decrease,"
          "scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=30")
    cmd += ["-map", "0:v:0", "-an", "-vf", vf, "-c:v", "libx264", "-preset", "slow", "-crf", "28",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "poster.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "0.2", "-i", str(out), "-frames:v", "1", str(png)],
                       check=True)
        im = Image.open(png).convert("RGB")
        widths = save_widths(im, slug)
    m = {"slug": slug, "kind": "vid", "w": im.size[0], "h": im.size[1], "widths": widths,
         "kb": out.stat().st_size // 1024}
    manifest[slug] = m
    print("vid", slug, im.size, f"{m['kb']}KB")
    return m


def process_youtube(vid_id):
    slug = f"yt-{vid_id.lower()}"
    m = manifest.get(slug)
    if m and not FORCE and all((IMG / f"{slug}-{W}.webp").exists() for W in m["widths"]):
        return m
    import urllib.request

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "t.jpg"
        for name in ("maxresdefault", "hqdefault"):
            try:
                urllib.request.urlretrieve(f"https://i.ytimg.com/vi/{vid_id}/{name}.jpg", p)
                break
            except Exception:
                continue
        im = Image.open(p).convert("RGB")
        widths = save_widths(im, slug)
    m = {"slug": slug, "kind": "img", "w": im.size[0], "h": im.size[1], "widths": widths}
    manifest[slug] = m
    return m


def media(item):
    src = item["src"]
    if item["type"] == "vid" or src.lower().endswith(".gif"):
        m = process_video(src, item.get("start", 0), item.get("dur"))
    else:
        m = process_image(src, item.get("crop"))
    used.add(m["slug"])
    return m


# ---------------------------------------------------------------- markup


def srcset(m, p):
    return ", ".join(f"{p}img/{m['slug']}-{W}.webp {W}w" for W in m["widths"])


def largest(m, p):
    return f"{p}img/{m['slug']}-{m['widths'][-1]}.webp"


def img_tag(m, p, sizes, alt="", eager=False, cls=""):
    mid = [W for W in m["widths"] if W <= 1280][-1]
    cls_attr = f' class="{cls}"' if cls else ""
    return (f'<img{cls_attr} src="{p}img/{m["slug"]}-{mid}.webp" '
            f'srcset="{srcset(m, p)}" sizes="{sizes}" width="{m["w"]}" height="{m["h"]}" '
            f'alt="{esc(alt)}" {"fetchpriority=high" if eager else "loading=lazy"} decoding="async">')


def video_tag(m, p, controls=False):
    poster = f"{p}img/{m['slug']}-{[W for W in m['widths'] if W <= 1280][-1]}.webp"
    if controls:
        return (f'<video controls playsinline preload="none" poster="{poster}" width="{m["w"]}" height="{m["h"]}">'
                f'<source src="{p}video/{m["slug"]}.mp4" type="video/mp4"></video>')
    return (f'<video class="loop" muted loop playsinline preload="none" poster="{poster}" '
            f'data-src="{p}video/{m["slug"]}.mp4" width="{m["w"]}" height="{m["h"]}"></video>')


def lb_attrs(m, p, cap):
    if m["kind"] == "vid":
        return (f'data-lb="vid" data-src="{p}video/{m["slug"]}.mp4" '
                f'data-poster="{largest(m, p)}" data-cap="{esc(cap)}"')
    return (f'data-lb="img" data-src="{largest(m, p)}" data-srcset="{srcset(m, p)}" '
            f'data-w="{m["w"]}" data-h="{m["h"]}" data-cap="{esc(cap)}"')


CHEV = ('<svg class="chev" aria-hidden="true" width="{0}" height="{0}" viewBox="0 0 14 14" fill="none">'
        '<path d="M3 5.25L7 9.25L11 5.25" stroke="currentColor" stroke-width="{1}" stroke-linecap="round" '
        'stroke-linejoin="round"></path></svg>')


def tile(item, p=""):
    m = media(item)
    ar = m["w"] / m["h"]
    inner = video_tag(m, p) if m["kind"] == "vid" else img_tag(m, p, f"{min(round(320 * ar), 1400)}px", item["alt"])
    badge = '<span class="badge">Video</span>' if m["kind"] == "vid" else ""
    cls = "tile wide" if item.get("wide") else "tile"
    return (f'<figure class="{cls}" style="--ar:{ar:.4f}">'
            f'<button class="zoom" type="button" {lb_attrs(m, p, item["cap"])} aria-label="Enlarge: {esc(item["cap"])}">'
            f'{inner}{badge}</button>'
            f'<figcaption>{esc(item["cap"])}</figcaption></figure>')


def strip(items):
    return f'<div class="strip" data-gallery>{"".join(tile(i) for i in items)}</div>'


ARROWS = ('<button class="arrow prev" type="button" aria-label="Previous photos">' + CHEV.format(16, 1.4) + '</button>'
          '<button class="arrow next" type="button" aria-label="Next photos">' + CHEV.format(16, 1.4) + '</button>')


def row_count(items):
    v = sum(1 for i in items if i["type"] == "vid" or i["src"].lower().endswith(".gif"))
    n = len(items) - v
    parts = []
    if n:
        parts.append(f'{n} photo{"" if n == 1 else "s"}')
    if v:
        parts.append(f'{v} video{"" if v == 1 else "s"}')
    return ", ".join(parts)


def row(label, items):
    """A category: title, count and arrows on one line, then the photos."""
    return (f'<div class="cat" data-row><div class="row-head"><h4>{esc(label)}</h4>'
            f'<div class="row-nav"><span class="row-count" data-label="{row_count(items)}">{row_count(items)}</span>{ARROWS}</div></div>'
            f'{strip(items)}</div>')


def site_link(url):
    domain = url.split("//")[1].strip("/").replace("www.", "")
    return f'<a class="pill" href="{url}" rel="noopener" target="_blank">{domain} <span aria-hidden="true">↗</span></a>'


CAT = dict(C.CATEGORIES)


def stages(co):
    """Development / Manufacturing / Launch, each a list of (label, items)."""
    out = []
    for phase, keys in C.PHASES:
        rows = []
        # A row key can hold several categories ("production team"); it sits in the phase of the first one.
        for k in keys:
            for rk, items in co["rows"].items():
                if rk.split()[0] == k and items:
                    rows.append((co.get("row_labels", {}).get(rk) or CAT[k], items))
        if rows:
            out.append((phase, rows))
    return out


def count_line(co):
    items = [i for _, rows in stages(co) for _, its in rows for i in its] + co["rows"].get("unboxing", [])
    v = sum(1 for i in items if i["type"] == "vid")
    n = len(items) - v
    line = f'{n} photo{"" if n == 1 else "s"}'
    if v:
        line += f' and {v} video{"" if v == 1 else "s"}'
    return line + " inside"


def card(co):
    hero = media(co["hero"])
    c1, c2 = C.CARD_TONES[co["id"]]
    cid = co["id"]
    facts = "".join(
        f'<div class="split fact"><h3>{esc(t)}</h3><ul>{"".join(f"<li>{esc(x)}</li>" for x in xs)}</ul></div>'
        for t, xs in co["facts"])
    loops = ""
    if co.get("loops"):
        loops = '<div class="loops" data-gallery>' + "".join(
            f'<figure><button class="zoom" type="button" {lb_attrs(media(v), "", v["cap"])} '
            f'aria-label="Enlarge: {esc(v["cap"])}">{video_tag(media(v), "")}<span class="badge">Video</span></button>'
            f'<figcaption>{esc(v["cap"])}</figcaption></figure>'
            for v in co["loops"]) + "</div>"
    unboxing = ""
    if co["rows"].get("unboxing"):
        unboxing = f'<div class="unboxing">{row("Unboxing", co["rows"]["unboxing"])}</div>'
    st = ""
    for i, (phase, rows) in enumerate(stages(co)):
        cats = "".join(row(label, items) for label, items in rows)
        st += (f'<div class="stage" data-stage data-open>'
               f'<button class="stage-head" type="button" aria-expanded="true" '
               f'aria-controls="{cid}-{i}">{phase}{CHEV.format(20, 1.25)}</button>'
               f'<div class="stage-body" id="{cid}-{i}">{cats}</div></div>')
    return f"""
    <section class="card" id="{cid}" data-card data-section style="--c1:{c1};--c2:{c2}">
      <button class="card-face" type="button" aria-expanded="false" aria-controls="{cid}-body">
        <span class="card-id">
          <span><span class="small">{esc(co["years"])}</span><span class="card-name">{esc(co["name"])}</span><span class="card-role">{esc(co["role"])}</span></span>
          <span><span class="card-count">{count_line(co)}</span><span class="pill solid" aria-hidden="true"><span class="cta">Open project</span>{CHEV.format(14, 1.5)}</span></span>
        </span>
        {img_tag(hero, "", "(max-width: 640px) 100vw, 640px", co["hero"]["alt"])}
      </button>
      <div class="card-peek" aria-hidden="true"><div class="split"><div></div><p class="light">{esc(co["intro"])}</p></div></div>
      <div class="card-body" id="{cid}-body" hidden>
        <div class="split"><div aria-hidden="true"></div><div class="where"><p class="muted">{esc(co["place"])}</p>{site_link(co["url"])}</div></div>
        <div class="split card-intro"><div aria-hidden="true"></div><p class="light">{esc(co["intro"])}</p></div>
        <div class="facts">{facts}</div>
        {loops}
        {unboxing}
        <div class="stages">{st}</div>
      </div>
    </section>"""


def hero_section():
    s = C.SITE
    pm = media(s["portrait"])
    stats = "".join(f'<div><b>{esc(a)}</b><span>{esc(b)}</span></div>' for a, b in s["stats"])
    return f"""
<section class="hero wrap" id="top">
  <div class="hero-row">
    <div class="hero-text">
      <h1>{esc(s["statement"])}</h1>
      <p class="lede">{esc(s["sub"])}</p>
    </div>
    <div class="hero-img">{img_tag(pm, "", "(max-width: 640px) 100vw, 300px", s["portrait"]["alt"], eager=True)}</div>
  </div>
  <div class="stats">{stats}</div>
</section>"""


def now_section():
    n = C.NOW
    return f"""
<section class="now" id="{n["id"]}" data-section data-row>
  <div class="wrap">
    <h2 class="title">{esc(n["chapter"])}</h2>
    <div class="now-row">
      <div class="now-id">
        <p class="now-tag"><i aria-hidden="true"></i>Now · {esc(n["years"])}</p>
        <h3 class="now-name">{esc(n["name"])}</h3>
        <p class="now-role">{esc(n["role"])}<br><span class="muted">{esc(n["place"])}</span></p>
        {site_link(n["url"])}
      </div>
      <p class="light">{esc(n["intro"])}</p>
    </div>
  </div>
  <div class="wrap now-nav"><div class="row-nav">{ARROWS}</div></div>
  <div class="now-strip">{strip(n["items"])}</div>
</section>"""


def before_section():
    b = C.BEFORE
    by_id = {c["id"]: c for c in C.COMPANIES}
    cards = "".join(card(by_id[i]) for i in C.CARD_ORDER)
    return f"""
<section class="before">
  <div class="wrap">
    <h2 class="title">{esc(b["chapter"])}</h2>
    <p class="lede">{esc(b["sub"])}</p>
  </div>
  <div class="cards">{cards}
  </div>
</section>"""


def photos_section():
    figs = ""
    for it in C.PHOTOS:
        m = media(it)
        figs += (f'<figure><button class="zoom" type="button" {lb_attrs(m, "", it["cap"])} aria-label="Enlarge: {esc(it["cap"])}">'
                 f'{img_tag(m, "", "(max-width: 700px) 50vw, 300px", it["alt"])}</button></figure>')
    return f"""
<section class="photos" id="photography" data-section>
  <div class="wrap">
    <div class="sec-head"><h2 class="title">Product photography (not AI)</h2><p>I shoot the products I make. Studio, close-ups and live shots.</p></div>
    <div class="masonry" data-gallery>{figs}</div>
  </div>
</section>"""


def videos_section():
    cards = ""
    for vid_id, title in C.VIDEOS:
        m = process_youtube(vid_id)
        used.add(m["slug"])
        cards += (f'<figure class="yt"><button type="button" class="yt-play" data-yt="{vid_id}" aria-label="Play: {esc(title)}">'
                  f'{img_tag(m, "", "(max-width: 700px) 100vw, 400px", "")}<span class="play" aria-hidden="true"></span></button>'
                  f'<figcaption>{esc(title)}</figcaption></figure>')
    return f"""
<section class="videos wrap" id="video" data-section>
  <div class="sec-head"><h2 class="title">On video</h2><p>Design, manufacturing and launch of Ryder One, on the Ryder channel.</p></div>
  <div class="yt-grid">{cards}</div>
</section>"""


SOCIAL_ICONS = {
    "LinkedIn": '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M5 3.6a2.1 2.1 0 1 1-4.2 0 2.1 2.1 0 0 1 4.2 0ZM1.1 8h3.8v13H1.1V8Zm6.3 0H11v1.8h.1c.5-.9 1.8-2.1 3.8-2.1 4 0 4.8 2.6 4.8 6.1V21h-3.8v-6.3c0-1.5 0-3.4-2.1-3.4s-2.4 1.6-2.4 3.3V21H7.4V8Z"/></svg>',
    "Instagram": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="17.4" cy="6.6" r="1.2" fill="currentColor"/></svg>',
    "X": '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M17.8 2.5h3.2l-7 8 8.2 11h-6.4l-5-6.6-5.8 6.6H1.8l7.5-8.6L1.4 2.5H8l4.6 6 5.2-6Zm-1.1 17.1h1.8L7.4 4.3H5.5l11.2 15.3Z"/></svg>',
}


def about_section():
    """Closing block in the top's style: round photo, short title, one paragraph, social pills."""
    a = C.ABOUT
    pm = media(a["portrait"])
    lead = esc(a["lead"])
    lead = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", lead)
    head_words, tail = lead.rsplit(" ", 3)[0], " ".join(lead.rsplit(" ", 3)[1:])
    lead = f'{head_words} <span class="nb">{tail}</span>'
    socials = "".join(
        f'<a class="h-pill o-social" href="{u}" rel="noopener" target="_blank">{SOCIAL_ICONS.get(n, "")}<b>{esc(n)}</b></a>'
        for n, u in C.SITE["links"])
    return f"""
<section class="outro" id="about">
  <div class="o-photo">{img_tag(pm, "", "192px", "Julien Nérée")}</div>
  <h2 class="o-title">{esc(a["title"])}</h2>
  <p class="h-lead o-lead">{lead}</p>
  <div class="h-pills o-socials">{socials}</div>
</section>"""


def asset_version(files=("assets/site.css", "assets/site.js")):
    h = hashlib.md5()
    for f in files:
        h.update((ROOT / f).read_bytes())
    return h.hexdigest()[:8]


NAV = [("larkin", "Larkin"), ("ryder", "Ryder"), ("soundbrenner", "Soundbrenner"),
       ("transcelestial", "Transcelestial"), ("photography", "Photography"), ("video", "Video")]


def head(title, description, canonical, og_image, p, fonts, css, v, extra="", html_class=""):
    cls = f' class="{html_class}"' if html_class else ""
    return f"""<!doctype html>
<html lang="en"{cls}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{C.SITE["url"]}{canonical}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:image" content="{C.SITE["url"]}{og_image}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#ffffff">
<link rel="icon" href="{p}favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{fonts}" rel="stylesheet">
<link rel="stylesheet" href="{p}assets/{css}?v={v}">
<script defer src="{p}assets/site.js?v={v}"></script>
{extra}</head>"""


LIGHTBOX = """<dialog class="lb" aria-label="Image viewer">
  <div class="lb-stage"></div>
  <p class="lb-cap"><span class="lb-n label"></span><span class="lb-t"></span></p>
  <button class="lb-btn lb-close" type="button" aria-label="Close">×</button>
  <button class="lb-btn lb-prev" type="button" aria-label="Previous">←</button>
  <button class="lb-btn lb-next" type="button" aria-label="Next">→</button>
</dialog>"""


def page(title, description, body, p="", og_image="img/og.jpg", canonical=""):
    """Article pages: keep their own stylesheet."""
    v = asset_version()
    nav = "".join(f'<a href="{p}#{i}">{n}</a>' for i, n in NAV)
    fonts = "https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap"
    return f"""{head(title, description, canonical, og_image, p, fonts, "site.css", v)}
<body>
<header class="top">
  <div class="wrap top-inner">
    <a class="brand" href="{p or "#"}">Julien Nérée</a>
    <button class="menu-btn" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Menu"><i></i><i></i></button>
    <nav class="nav" id="site-nav" aria-label="Sections">{nav}</nav>
  </div>
</header>
<main>{body}</main>
<footer class="foot wrap">
  <span>© 2026 Julien Nérée</span>
  <span>{" ".join(f'<a href="{u}" rel="noopener" target="_blank">{n}</a>' for n, u in C.SITE["links"])}</span>
</footer>
{LIGHTBOX}
</body>
</html>
"""


def hero_v2():
    """Centred top: avatar, three-line headline, number pills, a story with company logos, a video card."""
    h = C.HERO
    pm = media(h.get("avatar") or C.SITE["portrait"])
    lines = "".join(f'<span class="ln-mask"><span class="ln">{esc(l)}</span></span>' for l in h["lines"])
    pills = "".join(f'<li class="h-pill"><b>{esc(a)}</b> {esc(b)}</li>' for a, b in h["pills"])

    def co(m):
        name, logo = C.COMPANY_LOGOS[m.group(1)]
        return (f'<a class="co" href="#{m.group(1)}"><img class="co-icon" src="{logo}" alt="" width="20" height="20">'
                f'{esc(name)}</a>')
    # Hold the last three words together so the paragraph never ends on a short line.
    head_words, tail = h["lead"].rsplit(" ", 3)[0], " ".join(h["lead"].rsplit(" ", 3)[1:])
    lead = esc(head_words) + " \x00" + esc(tail) + "\x01"
    lead = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", lead)
    lead = re.sub(r"\{co:(\w+)\}", co, lead)
    lead = lead.replace("\x00", '<span class="nb">').replace("\x01", "</span>")
    mv = media(h["media"])
    poster = f"img/{mv['slug']}-{[W for W in mv['widths'] if W <= 1280][-1]}.webp"
    return f"""
<section class="hero2" id="top">
  <div class="h-avatar">{img_tag(pm, "", "128px", "Julien Nérée", eager=True)}</div>
  <h1 class="h-title" aria-label="{esc(" ".join(h["lines"]))}">{lines}</h1>
  <ul class="h-pills" aria-label="In numbers">{pills}</ul>
  <p class="h-lead">{lead}</p>
  <figure class="h-media">
    <video muted loop playsinline autoplay preload="auto" poster="{poster}" src="video/{mv['slug']}.mp4" width="{mv['w']}" height="{mv['h']}"></video>
    <figcaption>{esc(h["media"]["cap"])}</figcaption>
  </figure>
</section>"""


def build_index(out="index.html", hero=None, preview=False):
    s = C.SITE
    v = asset_version(("assets/home.css", "assets/site.js", "assets/hero2.css", "assets/intro.js"))
    nav = "".join(f'<a href="#{i}">{n}</a>' for i, n in NAV)
    fonts = "https://fonts.googleapis.com/css2?family=Archivo:wght@300;400;500&display=swap"
    extra, html_class = "", ""
    if preview:
        fonts = ("https://fonts.googleapis.com/css2?family=Archivo:wght@300;400;500;600"
                 "&family=Instrument+Serif:ital@1&display=swap")
        extra = (f'<link rel="stylesheet" href="assets/hero2.css?v={v}">\n'
                 f'<script defer src="assets/intro.js?v={v}"></script>\n'
                 '<script>setTimeout(function(){document.documentElement.classList.remove("is-intro")},4500)</script>\n')
        html_class = "is-intro"
    body = (hero or hero_section)() + now_section() + before_section() + photos_section() + videos_section() + about_section()
    links = "".join(f'<a href="{u}" rel="noopener" target="_blank">{n}</a>' for n, u in s["links"])
    html = f"""{head(s["title"], s["description"], "", "img/og.jpg", "", fonts, "home.css", v, extra, html_class)}
<body>
<header class="top">
  <div class="wrap top-inner">
    <a class="brand" href="#top">Julien Nérée</a>
    <button class="menu-btn" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Menu"><i></i><i></i></button>
    <nav class="nav" id="site-nav" aria-label="Sections">{nav}</nav>
  </div>
</header>
<main>{body}</main>
<footer class="foot wrap">
  <span>© 2026 Julien Nérée</span>
</footer>
{LIGHTBOX}
</body>
</html>
"""
    (ROOT / out).write_text(html)


PH = re.compile(r"\{\{(img|video):([^|}]+)\|?([^}]*)\}\}")


def build_articles():
    for a in C.ARTICLES:
        src = (BUILD / "articles" / f"{a['slug']}.html").read_text()
        cover = re.search(r"<!-- cover: (\S+) -->", src)
        src = re.sub(r"<!-- cover: \S+ -->\n?", "", src)
        p = "../"

        def repl(mt):
            kind, path, cap = mt.group(1), mt.group(2), mt.group(3).strip()
            m = media({"type": "vid" if kind == "video" else "img", "src": path})
            if m["kind"] == "vid":
                inner = video_tag(m, p, controls=(kind == "video"))
            else:
                inner = img_tag(m, p, "(max-width: 760px) 100vw, 720px", re.sub("<[^>]+>", "", cap))
            fc = f"<figcaption>{cap}</figcaption>" if cap else ""
            plain = re.sub("<[^>]+>", "", cap)
            if kind == "video":
                return f'<figure class="a-fig">{inner}{fc}</figure>'
            return f'<figure class="a-fig"><button class="zoom" type="button" {lb_attrs(m, p, plain)} aria-label="Enlarge">{inner}</button>{fc}</figure>'

        body_html = PH.sub(repl, src)
        cover_html = ""
        if cover:
            cm = media({"type": "img", "src": cover.group(1)})
            cover_html = f'<figure class="a-cover">{img_tag(cm, p, "(max-width: 1100px) 100vw, 1080px", a["title"], eager=True)}</figure>'
        body = f'''
<article class="article">
  <header class="a-head wrap-narrow">
    <a class="back label" href="../">← Home</a>
    <p class="label">{esc(a["kind"])} · {esc(a["date"])}</p>
    <h1>{esc(a["title"])}</h1>
  </header>
  <div class="wrap-wide">{cover_html}</div>
  <div class="a-body wrap-narrow" data-gallery>{body_html}</div>
  <p class="wrap-narrow a-end"><a href="../">← Home</a></p>
</article>'''
        out = ROOT / a["slug"]
        out.mkdir(exist_ok=True)
        (out / "index.html").write_text(
            page(f"{a['title']} — Julien Nérée", a["description"], body, p=p, canonical=f"{a['slug']}/"))
        print("article", a["slug"])


def build_og():
    out = IMG / "og.jpg"
    if out.exists() and not FORCE:
        return
    im = ImageOps.exif_transpose(Image.open(resolve(C.COMPANIES[0]["hero"]["src"]))).convert("RGB")
    ImageOps.fit(im, (1200, 630), Image.LANCZOS).save(out, "JPEG", quality=84)


def main():
    IMG.mkdir(exist_ok=True)
    VID.mkdir(exist_ok=True)
    build_index("index.html", hero_v2, preview=True)
    build_articles()
    build_og()
    # Drop outputs of media that content.py no longer uses.
    for slug in [s for s in manifest if s not in used]:
        for W in manifest[slug]["widths"]:
            (IMG / f"{slug}-{W}.webp").unlink(missing_ok=True)
        (VID / f"{slug}.mp4").unlink(missing_ok=True)
        del manifest[slug]
        print("removed", slug)
    MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    total = sum(f.stat().st_size for f in list(IMG.iterdir()) + list(VID.iterdir()))
    print(f"done. media: {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
