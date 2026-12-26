"""Poster layouts with one edge-to-edge image panel and fixed local typography."""

from latch_core import ASSETS, MAX_JSON, parse_json, read, require


def typography(box, size, baseline, *, font="sans", color="ink", align="left", **extra):
    return dict(box=box, font=font, size=size, baseline=baseline, color=color, align=align, **extra)


def gallery():
    # The starter subsequently assigns the approved assets and copy to these positions.
    def signature(x, y, width):
        return [
            dict(type="image", image="logo.png", fit="contain", box=[x, y, 64, 64]),
            dict(type="text", **typography([x + 80, y, width - 80, 65], 47, 49, font="display")),
        ]

    def line(x, y, width):
        return dict(type="rect", box=[x, y, width, 2], fill="accent")

    def label(box, size, baseline, align="left"):
        return dict(type="text", **typography(box, size, baseline, color="accent", align=align))

    def upright(height, split):
        fixed = signature(59, split + 34, 450)
        fixed += [
            label([520, split + 39, 500, 54], 23, 35, "right"),
            line(60, split + 125, 960),
            label([730, split + 307, 290, 69], 23, 41, "right"),
        ]
        return dict(
            size=[1080, height],
            background="paper",
            fixed=fixed,
            slots={
                "scene": {"box": [0, 0, 1080, split], "fit": "cover"},
                "headline": typography([56, split + 148, 968, 146], 114, 104, font="display"),
                "note": typography([60, split + 301, 654, 83], 34, 48),
            },
        )

    return {
        "portrait": upright(1350, 914),
        "square": upright(1080, 666),
        "story": upright(1920, 1216),
        "landscape": dict(
            size=[1200, 628],
            background="paper",
            fixed=signature(640, 45, 514)
            + [label([644, 162, 508, 52], 22, 32), line(644, 136, 508), label([644, 525, 508, 58], 22, 34)],
            slots={
                "scene": {"box": [0, 0, 592, 628], "fit": "cover"},
                "headline": typography(
                    [640, 224, 516, 183], 80, 67, font="display", lines=2, line_height=88, wrap=True
                ),
                "note": typography([643, 425, 509, 80], 27, 31, lines=2, line_height=36, wrap=True),
            },
        ),
    }


def starters(style):
    require(style in ("editorial", "gallery"), "BRIEF", "Choose editorial or gallery as the poster style.")
    if style == "gallery":
        return gallery()
    return parse_json(read(ASSETS / "layouts" / "editorial.json", MAX_JSON))["layouts"]


def identity(brief, name, items):
    """An approved symbol, complete wordmark, typed name or intentionally unbranded design."""
    mode = brief.get("logo_mode", "mark")
    logo, title = items[:2]
    if mode == "none":
        return []
    if mode == "type":
        left = logo["box"][0]
        title["box"][2] += title["box"][0] - left
        title["box"][0] = left
        title["text"] = brief["brand"]
        return [title]
    logo["image"] = "logo.png"
    if mode == "wordmark":
        logo["box"][2] = 475 if name == "landscape" else 420
        logo["focus"] = [0, 50]
        return [logo]
    title["text"] = brief["brand"]
    return [logo, title]
