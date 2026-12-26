"""Offline review pages and exact RGB comparisons for BrandLatch."""

from html import escape

from PIL import ImageChops, ImageDraw, ImageOps

from latch_core import require


def difference(before, after, regions):
    """Count a pixel once if any of its RGB channels changed. Boxes are half-open."""
    require(
        before.mode == after.mode == "RGB" and before.size == after.size,
        "CANVAS",
        "Comparison requires identical RGB canvas dimensions.",
    )
    channels = ImageChops.difference(before, after).split()
    maximum = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    mask = maximum.point([0] + [255] * 255)
    total = mask.histogram()[255]
    fields = {}
    outside = mask.copy()
    for field, rect in regions.items():
        x, y, right, bottom = rect
        amount = mask.crop(rect).histogram()[255]
        outside.paste(0, rect)
        fields[field] = {"box": [x, y, right - x, bottom - y], "pixels": amount}
    bad = outside.histogram()[255]
    require(
        not bad,
        "OUTSIDE_CHANGE",
        f"{bad:,} pixel{'s' if bad != 1 else ''} changed outside the requested boxes. Do not use this export.",
    )
    require(
        total == sum(r["pixels"] for r in fields.values()),
        "OVERLAP",
        "Editable boxes are counted more than once.",
    )
    return {"pixels": total, "outside": bad, "fields": fields}, mask


def markup(src, regions, mask=None):
    """A visual aid only. Trust the measured counts, never the preview colors."""
    ink, accent = "#1C2729", "#FFCD43"
    preview = ImageOps.colorize(ImageOps.grayscale(src), "#A7B2B0", "#F4F5F1")
    if mask is not None:
        preview.paste("#AA1E47", (0, 0, *src.size), mask)
    draw = ImageDraw.Draw(preview)
    for region in regions.values():
        x, y, r, b = region
        stroke = max(2, min(src.size) // 300)
        draw.rectangle((x, y, r - 1, b - 1), outline=ink, width=stroke)
        if r - x > 4 * stroke and b - y > 4 * stroke:
            draw.rectangle(
                (x + stroke, y + stroke, r - 1 - stroke, b - 1 - stroke), outline=accent, width=stroke
            )
    return preview


CSS = """*{box-sizing:border-box}body{margin:0;background:#F4F2EB;color:#153735;
font:16px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}
main{max-width:1150px;width:93%;margin:0 auto;padding:34px 0 64px}header,footer{padding:12px 0;
display:flex;flex-wrap:wrap;gap:14px;justify-content:space-between;align-items:center}
header{border-bottom:1px solid #98AE9F}header b{font-size:22px;letter-spacing:-.9px}
h1{font:normal clamp(2.3rem,5.5vw,4.5rem)/1.05 Georgia,serif;letter-spacing:-.04em;margin:38px 0 12px}
h2{font-size:22px;line-height:1.2;letter-spacing:-.03em;margin:0 0 6px}
p{max-width:72ch;margin:6px 0 18px;color:#36504C}section{background:#fff;padding:clamp(14px,2.7vw,32px);
border-radius:15px;margin:22px 0;break-inside:avoid}nav{display:flex;gap:10px;flex-wrap:wrap}
small,figcaption{font-weight:650;color:#345853;font-size:13px}a{color:#055D55;text-underline-offset:3px}
a:focus-visible{outline:3px solid #E48A37;outline-offset:4px}figure{flex:1;margin:0;min-width:0}
.grid{display:flex;align-items:flex-start;gap:14px;margin:18px 0}img{display:block;max-height:76vh;
width:100%;height:auto;object-fit:contain;object-position:top left;margin:6px 0;border:1px solid #E1E4DF}
code{font-size:14px;word-break:break-word;background:#F1F4ED;padding:2px 5px;border-radius:4px}
li{padding:2px 0}strong{color:#0B5440}details{padding-top:5px}summary{cursor:pointer;display:list-item}
@media(max-width:630px){.grid{display:block}figure{margin:20px 0}main{width:94%}h1{margin-top:26px}}"""


def plate(path, label):
    return (
        f'<figure><figcaption><a href="{path}">{label} ↗</a></figcaption>'
        f'<a href="{path}"><img loading="lazy" alt="{label} at full resolution" src="{path}"></a></figure>'
    )


def page(brand, title, instructions, sections, digest, record, id_label="Template"):
    jump = " ".join(
        f'<a href="#p{idx}">{escape(title_)}</a>' for idx, (title_, _) in enumerate(sections, 1)
    )
    body = "".join(
        f'<section id="p{idx}"><h2>{escape(title_)}</h2>{content}</section>'
        for idx, (title_, content) in enumerate(sections, 1)
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' file:">
<title>{escape(brand)} · {title}</title><style>{CSS}</style></head>
<body><main><header><b>BrandLatch</b><small>{escape(brand)} &nbsp; / &nbsp; Local review</small></header>
<h1>{title}</h1><p>{instructions}</p><nav aria-label="Formats">{jump}</nav>
{body}<footer><a href="{record}">View the record</a><small>{escape(id_label)} <code>{digest[:16]}</code></small>
<a href="#">Back to top</a></footer></main></body></html>
""".encode("utf-8")


def preview_page(kit, digest):
    sections = []
    for name, layout in sorted(kit.layouts.items()):
        w, h = layout["size"]
        note = []
        for field, style in sorted(layout["slots"].items()):
            if field not in kit.editable:
                note.append(f"<li><code>{field}</code> · frozen in every layout</li>")
                continue
            rule = kit.fields[field]
            box = ", ".join(str(n) for n in style["box"])
            if rule["type"] == "image":
                detail = f"image · {style.get('fit', 'cover')} · focus {style.get('focus', [50, 50])}"
            else:
                detail = (
                    f"{escape(kit.fonts[style['font']])} · {style['size']} px · {style.get('lines', 1)} line(s)"
                    f" · ink {kit.palette[style['color']]} · baseline {style['baseline']} px"
                )
                if "fill" in style:
                    detail += f" · cover {kit.palette[style['fill']]}"
                if "choices" in rule:
                    detail += " · fixed options"
            if rule["default"] is None:
                detail += " · original pixels retained until edited"
            note.append(f"<li><code>{field}</code> [{box}] &nbsp; {detail}</li>")
        fixed = plate(f"baseline/{name}.png", "Original")
        zones = plate(f"zones/{name}.png", "Editable areas")
        sections.append(
            (
                name,
                f"<p>{w} × {h} px</p><div class='grid'>{fixed}{zones}</div>"
                f"<strong>Left, top, width and height in pixels</strong><ul>{''.join(note)}</ul>",
            )
        )
    return page(
        kit.spec["brand"],
        "Review your template",
        "Inspect each original and its outlined fields. Check the logo, colors, type and crop. "
        "Everything inside a selected box can be replaced. Adjust the draft before locking if a box covers artwork.",
        sections,
        digest,
        "preview.json",
    )


def export_page(kit, report):
    sections, changed, outside = [], 0, 0
    for entry in report["images"]:
        count = entry["pixels"]
        changed += count
        outside += entry["outside"]
        items = []
        for name, stats in sorted(entry["fields"].items()):
            box = ", ".join(str(n) for n in stats["box"])
            count_label = f"{stats['pixels']:,} pixels" if stats["pixels"] else "no visible change"
            items.append(f"<li><code>{name}</code> [{box}] · {count_label}</li>")
        a = plate(entry["before"], "Before")
        b = plate(entry["output"], "After · export PNG")
        c = plate(entry["map"], "Change map")
        info = (
            f"<p>{entry['size'][0]} × {entry['size'][1]} px · {count:,} changed · "
            f"<strong>{entry['outside']:,} outside requested areas</strong></p>"
        )
        sections.append(
            (
                f"{entry['order']:02d} · {entry['id']} / {entry['layout']}",
                info + f"<div class='grid'>{a}{b}{c}</div><ul>{''.join(items)}</ul>",
            )
        )
    headline = "Changes within bounds" if changed else "No visible change"
    return page(
        kit.spec["brand"],
        headline,
        f"{len(sections)} PNG(s) · {changed:,} changed pixels · {outside:,} outside the requested areas. "
        "Rose marks changed pixels. Outlines show allowed areas and can cover edge pixels in the map. "
        "Inspect the full PNG for text and cropping. Share only the chosen files from images/.",
        sections,
        report["template"],
        "receipt.json",
    )
