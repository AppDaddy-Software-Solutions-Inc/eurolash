#!/usr/bin/env python3
"""Put each category page's service photos into its "Our Work" gallery.

Every category page has a row of service tiles near the top. This script makes
sure each tile's photo also appears in the page's "Our Work" gallery:

  * if you have uploaded assets/uploads/services/<slug>.jpg, that is used;
  * otherwise the tile's stand-in photo is used;
  * photos the gallery already shows are not added twice.

Re-run it after uploading or replacing service photos:

    python tools/sync-our-work.py            (from the repo root)
    python tools/sync-our-work.py --dry-run

Items it manages are marked data-svc-photo="<slug>" and are rewritten on each
run; the gallery's other photos are left alone. Pages without a gallery get
one, using the same settings as the Lash Lift page.
"""

import argparse
import html
import os
import re
import struct

PAGES = [
    "kingston-eyelash-extensions/index.html",
    "kingston-lash-lift/index.html",
    "kingston-brow-shaping-tinting/index.html",
    "kingston-permanent-makeup/index.html",
    "kingston-skin-rejuvenation/index.html",
]

GALLERY_SETTINGS = ('{&quot;lazyload&quot;:&quot;yes&quot;,&quot;gallery_layout&quot;:&quot;grid&quot;,'
                    '&quot;columns&quot;:4,&quot;columns_tablet&quot;:2,&quot;columns_mobile&quot;:1,'
                    '&quot;gap&quot;:{&quot;unit&quot;:&quot;px&quot;,&quot;size&quot;:10,&quot;sizes&quot;:[]},'
                    '&quot;gap_tablet&quot;:{&quot;unit&quot;:&quot;px&quot;,&quot;size&quot;:10,&quot;sizes&quot;:[]},'
                    '&quot;gap_mobile&quot;:{&quot;unit&quot;:&quot;px&quot;,&quot;size&quot;:10,&quot;sizes&quot;:[]},'
                    '&quot;link_to&quot;:&quot;file&quot;,&quot;aspect_ratio&quot;:&quot;3:2&quot;,'
                    '&quot;overlay_background&quot;:&quot;yes&quot;,&quot;content_hover_animation&quot;:&quot;fade-in&quot;}')

TAG = re.compile(r"<(/?)(div|section)[\s>]")
TILE = re.compile(r'<a class="svc-tile"[^>]*>\s*<span class="svc-tile__bg" style="background-image: '
                  r'url\(([^)]+)\), url\(([^)]+)\);"[^>]*>.*?<span class="svc-tile__title">(.*?)</span>', re.S)
MANAGED = re.compile(r'\s*<a class="e-gallery-item[^"]*" [^>]*data-svc-photo="[^"]*".*?</a>', re.S)


def block_end(s, start):
    depth = 0
    for m in TAG.finditer(s, start):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return s.index(">", m.start()) + 1
    raise ValueError("unbalanced markup")


def image_size(path):
    """(width, height) of a JPEG, PNG or WebP file, or (600, 800) if unknown."""
    with open(path, "rb") as fh:
        head = fh.read(64 * 1024)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", head[16:24])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        kind = head[12:16]
        if kind == b"VP8X":
            return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
        if kind == b"VP8 ":
            w, h = struct.unpack("<HH", head[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if kind == b"VP8L":
            b = head[21:25]
            return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
    if head[:2] == b"\xff\xd8":
        i = 2
        while i < len(head) - 9:
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", head[i + 2:i + 4])[0]
    return 600, 800


def key(path):
    """Compare photos by name, ignoring the -600w thumbnail suffix and extension."""
    return re.sub(r"-600w$", "", os.path.splitext(os.path.basename(path))[0])


def gallery_item(page_dir, src, slug, title, widget_id):
    rel = os.path.relpath(src, page_dir).replace("\\", "/")
    full = re.sub(r"-600w(\.\w+)$", r"\1", src)
    full = full if os.path.exists(full) else src
    w, h = image_size(src)
    label = html.escape(html.unescape(title) + " by EuroLash, Kingston Ontario", quote=True)
    return (f'\n\t\t\t\t\t\t\t<a class="e-gallery-item elementor-gallery-item elementor-animated-content" '
            f'href="{os.path.relpath(full, page_dir).replace(chr(92), "/")}" data-elementor-open-lightbox="yes" '
            f'data-elementor-lightbox-slideshow="{widget_id}" data-elementor-lightbox-title="{label}" data-svc-photo="{slug}">'
            f'\n\t\t\t\t\t<div class="e-gallery-image elementor-gallery-item__image" data-thumbnail="{rel}" '
            f'data-width="{w}" data-height="{h}" aria-label="{label}" role="img" ></div>'
            f'\n\t\t\t\t\t\t\t\t\t\t\t<div class="elementor-gallery-item__overlay"></div>'
            f'\n\t\t\t\t\t\t\t\t\t\t\t\t\t\t</a>')


def gallery_widget(widget_id):
    return (f'\t\t\t\t<div class="elementor-element elementor-element-{widget_id} elementor-widget elementor-widget-gallery" '
            f'data-id="{widget_id}" data-element_type="widget" data-e-type="widget" data-settings="{GALLERY_SETTINGS}" '
            f'data-widget_type="gallery.default">\n\t\t\t\t\t\t\t<div class="elementor-gallery__container">'
            f'\n\t\t\t\t\t</div>\n\t\t\t\t\t</div>\n')


def ensure_gallery(s):
    """Return page source with a gallery widget, creating an Our Work section if needed."""
    if "elementor-widget-gallery" in s:
        return s
    heading = s.find(">Our Work</h2>")
    if heading < 0:
        # Add an "Our Work" section (same markup as the skin page) after the service list.
        at = s.index("</section>", s.index('<section class="svc-list"')) + len("</section>\n")
        section = ('\t\t<div class="elementor-element elementor-element-012eae9 e-flex e-con-boxed e-con e-parent" data-id="012eae9" data-element_type="container" data-e-type="container">\n'
                   '\t\t\t\t\t<div class="e-con-inner">\n'
                   '\t\t<div class="elementor-element elementor-element-741ac58 e-con-full e-flex e-con e-child" data-id="741ac58" data-element_type="container" data-e-type="container">\n'
                   '\t\t\t\t<div class="elementor-element elementor-element-e7a8112 elementor-widget elementor-widget-heading" data-id="e7a8112" data-element_type="widget" data-e-type="widget" data-widget_type="heading.default">\n'
                   '\t\t\t\t\t<h2 class="elementor-heading-title elementor-size-default">Our Work</h2>\t\t\t\t</div>\n'
                   '\t\t\t\t</div>\n\t\t\t\t\t</div>\n\t\t\t\t</div>\n')
        s = s[:at] + section + s[at:]
        heading = s.find(">Our Work</h2>")
    # Put the gallery right after the heading widget.
    widget_start = s.rfind('<div class="elementor-element', 0, heading)
    at = block_end(s, widget_start)
    at = s.index("\n", at) + 1
    return s[:at] + gallery_widget("5c3a9e1") + s[at:]


def sync(page, dry_run):
    page_dir = os.path.dirname(page)
    s = open(page, encoding="utf-8", newline="").read()
    tiles = TILE.findall(s)
    if not tiles:
        print(f"  {page}: no service tiles, skipped")
        return
    s = ensure_gallery(s)
    m = re.search(r'elementor-widget-gallery" data-id="(\w+)"', s) or re.search(r'data-id="(\w+)"[^>]*data-widget_type="gallery.default"', s)
    widget_id = m.group(1)
    start = s.index('<div class="elementor-gallery__container">', s.index("elementor-widget-gallery"))
    end = block_end(s, start)
    container = MANAGED.sub("", s[start:end])
    existing = {key(p) for p in re.findall(r'data-thumbnail="([^"]+)"', container)}

    items, used = [], []
    for uploaded, fallback, title in tiles:
        uploaded = os.path.normpath(os.path.join(page_dir, uploaded))
        fallback = os.path.normpath(os.path.join(page_dir, fallback))
        src = uploaded if os.path.exists(uploaded) else fallback
        slug = key(uploaded)
        if key(src) in existing:
            continue
        existing.add(key(src))
        items.append(gallery_item(page_dir, src, slug, title.strip(), widget_id))
        used.append(f"{slug} ({'uploaded' if src == uploaded else 'stand-in'})")

    open_tag_end = container.index(">") + 1
    container = container[:open_tag_end] + "".join(items) + container[open_tag_end:]
    new = s[:start] + container + s[end:]
    print(f"  {page}: {len(items)} service photos" + (f" - {', '.join(used)}" if used else ""))
    if not dry_run:
        open(page, "w", encoding="utf-8", newline="").write(new)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    for page in PAGES:
        sync(page, args.dry_run)
    if args.dry_run:
        print("\ndry run - nothing written")


if __name__ == "__main__":
    main()
