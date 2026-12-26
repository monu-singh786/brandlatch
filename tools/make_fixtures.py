"""Build test-only geometry for legacy regressions. Never use this for client art."""

import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / "skills" / "brandlatch" / "tests/fixtures"
KIT = ROOT / "tidefold"
EXAMPLES = ROOT / "examples"
INK, PAPER, RUST = "#0D3734", "#FAF5E9", "#AF411F"


def mark():
    """A rising sun and three tapered wave bands."""
    im = Image.new("RGBA", (400, 400))
    pen = ImageDraw.Draw(im)
    pen.ellipse((10, 10, 390, 390), fill=INK)
    pen.ellipse((123, 74, 277, 228), fill=PAPER)
    for i in range(3):
        coords = []
        for x in range(42 + i * 20, 359 - i * 20):
            y = int(194 + i * 49 + 16 * math.sin((x / 316) * math.pi * 2 - 1.25))
            coords.append((x, y))
        pen.line(coords, fill=INK, width=44)
        pen.line(coords, fill=PAPER, width=20)
    im.save(KIT / "emblem.png")


def arrow():
    im = Image.new("RGBA", (400, 400))
    pen = ImageDraw.Draw(im)
    pen.ellipse((8, 8, 392, 392), fill=INK)
    pen.line([(117, 282), (276, 123)], width=22, fill=PAPER)
    pen.line([(121, 119), (282, 119), (282, 280)], width=22, fill=PAPER)
    im.save(KIT / "arrow.png")


def scene(forest=False):
    """Cut-paper landscape with a crisp skyline and tiny screen-print texture."""
    rng = random.Random(4129 + int(forest))
    s = 2
    w, h = 1400, 1400
    im = Image.new("RGB", (s * w, s * h), "#FFD89E" if forest else "#F8CE9F")
    d = ImageDraw.Draw(im)

    def pts(points):
        return [(round(x * s), round(y * s)) for x, y in points]

    def poly(color, *points):
        d.polygon(pts(points), fill=color)

    def line(color, size, *points):
        d.line(pts(points), fill=color, width=max(1, round(s * size)), joint="curve")

    def circle(x, y, r, color):
        d.ellipse(pts([(x - r, y - r), (x + r, y + r)]), fill=color)

    def mountain(color, points, noise=4):
        ridge = []
        for (x, y), (xx, yy) in zip(points, points[1:]):
            for i in range(x, xx, 4):
                j = (i - x) / (xx - x)
                ridge.append((i, y + j * (yy - y) + rng.uniform(-noise, noise)))
        poly(color, *ridge, (w + 1, points[-1][1]), (w + 1, h + 1), (0, h + 1))

    def pine(x, y, height, color):
        width = height * rng.uniform(0.19, 0.29)
        line(color, height * 0.023, (x, y), (x, y - height * 0.90))
        for i in range(10):
            t = i / 10
            tip = y - height * (0.99 - t * 0.69)
            r = width * (0.16 + 0.35 * t)
            bottom = tip + height * (0.135 + t * 0.12)
            poly(
                color,
                (x, tip),
                (x - r * rng.uniform(0.83, 1.32), bottom),
                (x - r * 0.36, bottom - height * 0.017),
                (x, bottom + height * 0.014),
                (x + r * rng.uniform(0.87, 1.23), bottom + height * rng.uniform(-0.02, 0.02)),
            )

    def sky(cx, cy, r):
        circle(cx, cy, r, "#E76B38" if not forest else "#E9A332")
        for x, y, width in [
            (45, 362, 220),
            (930, 457, 212),
            (332, 525, 192),
            (235, 379, 168),
            (676, 252, 117),
            (1023, 334, 326),
        ]:
            poly(
                "#FFE3B9",
                (x, y),
                (x + width * 0.4, y - 7),
                (x + width * 0.79, y - 6),
                (x + width, y),
                (x + width * 0.45, y + 3),
            )
        for x, y, r in [(601, 412, 38), (644, 377, 29), (552, 380, 20), (502, 424, 28)]:
            line(
                "#133E3B",
                max(2, r / 10),
                (x - r, y - r * 0.23),
                (x - 0.5 * r, y - r * 0.22),
                (x, y + r * 0.16),
                (x + 0.48 * r, y - r * 0.3),
                (x + r, y - r * 0.43),
            )

    if not forest:
        sky(887, 535, 172)
        mountain(
            "#EBA47C",
            [
                (0, 538),
                (164, 514),
                (290, 595),
                (448, 533),
                (506, 551),
                (602, 610),
                (723, 678),
                (974, 718),
                (1286, 599),
                (1400, 625),
            ],
        )
        mountain(
            "#9FA699", [(0, 465), (246, 589), (361, 653), (547, 648), (622, 686), (690, 705), (1400, 745)]
        )
        mountain(
            "#4C8078",
            [
                (0, 515),
                (133, 529),
                (257, 631),
                (396, 642),
                (546, 699),
                (684, 719),
                (1092, 745),
                (1400, 741),
            ],
        )
        poly("#318986", (0, 707), (1400, 707), (1400, 1400), (0, 1400))
        poly(
            "#73B1A3",
            (540, 707),
            (1400, 707),
            (1400, 774),
            (1056, 786),
            (1330, 793),
            (1122, 820),
            (745, 814),
            (814, 794),
            (889, 771),
            (536, 737),
        )
        for j in range(205):
            y = rng.uniform(710, 1080)
            x = rng.uniform(0, w)
            length = rng.uniform(4, 144)
            line(
                rng.choice(["#8EBEAD", "#5EA49C", "#BAD0B5"]),
                rng.uniform(0.75, 3.5),
                (x, y),
                (x + length, y - rng.random() * 2),
            )
        for j in range(89):
            y = rng.uniform(711, 960)
            x = rng.gauss(866, 42 + (y - 711) * 0.07)
            line("#FFE2AC", rng.uniform(1, 5), (x, y), (x + rng.uniform(12, 103), y))
        # A tiny white sail in the sun path.
        poly("#FFF0CB", (928, 757), (927, 808), (889, 808))
        poly("#F17840", (932, 763), (932, 808), (953, 808))
        poly(INK, (883, 814), (958, 814), (945, 823), (898, 823))
        poly(
            "#135F60",
            (1400, 686),
            (1254, 685),
            (1198, 700),
            (1124, 715),
            (1068, 756),
            (1146, 758),
            (1196, 777),
            (1260, 791),
            (1400, 799),
        )
        for _ in range(60):
            x = rng.uniform(1180, 1440)
            pine(x, 720 - 0.15 * (x - 1180), rng.uniform(20, 114), "#135F60")
        # Lighthouse and the long headland.
        poly(
            "#174B49",
            (0, 557),
            (231, 647),
            (382, 642),
            (480, 667),
            (591, 669),
            (707, 729),
            (723, 763),
            (807, 782),
            (712, 790),
            (774, 806),
            (477, 811),
            (418, 873),
            (0, 868),
        )
        poly(
            "#E48B58",
            (318, 656),
            (401, 637),
            (518, 656),
            (613, 664),
            (683, 708),
            (699, 739),
            (608, 693),
            (498, 687),
        )
        poly("#F4B477", (507, 663), (570, 671), (500, 672), (375, 648))
        for x, y in [(510, 696), (550, 714), (597, 714), (650, 738), (690, 763)]:
            poly("#276C62", (x, y), (x + 28, y + 43), (x - 2, y + 17), (x - 19, y + 28))
        poly("#F9E5C0", (405, 638), (419, 526), (452, 526), (471, 647))
        poly("#BC4B29", (414, 561), (459, 557), (463, 587), (411, 592))
        poly("#C68054", (442, 528), (452, 526), (471, 647), (453, 645))
        poly("#FCBD69", (414, 522), (414, 493), (456, 493), (456, 522))
        line(INK, 6, (414, 522), (414, 493), (456, 493), (456, 522))
        line(INK, 4, (435, 491), (435, 522))
        line(INK, 10, (400, 524), (470, 524))
        poly(INK, (396, 494), (435, 468), (473, 494))
        line(INK, 5, (435, 466), (435, 455))
        line(INK, 11, (430, 641), (430, 617))
        poly("#FDEACA", (352, 641), (352, 607), (383, 590), (408, 609), (408, 640))
        poly("#A94229", (342, 608), (380, 583), (416, 608))
        for x in range(3, 362, 9):
            pine(x, 684, rng.uniform(30, 224) * (1.39 - x / 350), "#174B49")
        poly(
            "#DE8554",
            (0, 743),
            (112, 736),
            (253, 816),
            (342, 835),
            (398, 868),
            (510, 899),
            (608, 955),
            (755, 976),
            (0, 1094),
        )
        for x, y, a in [(793, 1001, 85), (910, 989, 20), (568, 857, 52), (695, 838, 16), (1019, 914, 35)]:
            poly(
                "#123F40", (x - a, y), (x - a * 0.3, y - a * 0.28), (x + a * 0.41, y - a * 0.22), (x + a, y)
            )
        mountain(
            "#0D3838",
            [
                (0, 704),
                (190, 765),
                (259, 872),
                (482, 929),
                (597, 968),
                (691, 1030),
                (907, 1059),
                (1158, 975),
                (1400, 893),
            ],
        )
        for color, height, x, y in [
            ("#11514C", 488, 110, 872),
            ("#0C3636", 554, 36, 900),
            ("#0C3636", 286, 186, 861),
            ("#0C3636", 215, 256, 894),
            ("#0D3838", 520, 1350, 1018),
            ("#0D3838", 370, 1256, 1020),
            ("#0D3838", 187, 1177, 1021),
        ]:
            pine(x, y, height, color)
    else:
        sky(833, 494, 172)
        mountain("#CE7343", [(0, 706), (222, 504), (418, 638), (746, 492), (994, 638), (1400, 602)])
        mountain(
            "#855A3D", [(0, 578), (136, 657), (412, 526), (694, 669), (902, 700), (1096, 590), (1400, 390)]
        )
        mountain("#4C7456", [(0, 529), (238, 627), (619, 728), (782, 673), (855, 614), (1400, 641)])
        for j in range(138):
            x = rng.randint(0, 1400)
            y = 672 + 55 * math.cos(x / 223 + 3)
            pine(x, y + 86, rng.randint(70, 216), "#4C7456")
        mountain("#D8A343", [(0, 704), (375, 682), (795, 755), (1021, 691), (1400, 767)])
        for j in range(142):
            x = rng.randint(0, 1400)
            y = int(800 + 129 * math.cos(x / 301 + 3.9))
            if not 515 < x < 939:
                pine(x, y, rng.randint(123, 421), "#1F5B45")
        mountain("#1F5B45", [(0, 674), (378, 738), (750, 942), (978, 876), (1400, 695)])
        poly("#A2AD63", (0, 827), (346, 764), (755, 813), (945, 870), (1400, 858), (1400, 1400), (0, 1400))
        poly(
            "#FDE0A3",
            (787, 753),
            (662, 795),
            (879, 846),
            (611, 948),
            (806, 1030),
            (1103, 1225),
            (820, 1276),
            (427, 948),
            (811, 847),
            (640, 797),
        )
        for x, y, height in [
            (123, 1000, 890),
            (276, 925, 490),
            (392, 919, 338),
            (1257, 967, 847),
            (1109, 903, 482),
            (1006, 906, 297),
            (1376, 991, 681),
        ]:
            pine(x, y, height, "#103D37")
        mountain("#103D37", [(0, 797), (229, 860), (425, 966), (807, 1140), (1400, 787)])

    for _ in range(620):
        x, y = rng.randrange(w), rng.randrange(872, 1439)
        if y < 900 + 200 * math.sin(math.pi * x / w):
            continue
        a = rng.uniform(5, 40)
        poly(rng.choice(["#2A6961", "#20544D", "#416E54", "#E98B4A"]), (x, y), (x + a, y - a), (x + 4, y))
    # Grain and fine paper speckles, deterministic across repeated builds.
    im = im.resize((w, h), Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(im, "RGBA")
    for _ in range(20500):
        x, y = rng.randrange(w), rng.randrange(h)
        d.point((x, y), fill=(255, 241, 183, rng.randrange(5, 43)))
    im.save(EXAMPLES / "pines.png" if forest else KIT / "coast.png")


def style(box, font, size, baseline, color="ink", align="left", **extra):
    return dict(box=box, font=font, size=size, baseline=baseline, color=color, align=align, **extra)


def layouts():
    def label(content, *args, **kw):
        return dict(type="text", text=content, **style(*args, **kw))

    def icon(name, x, y, size):
        return dict(type="image", image=name + ".png", box=[x, y, size, size], fit="contain")

    def rect(x, y, w, h):
        return dict(type="rect", box=[x, y, w, h], fill="ink")

    def upright(height, margin, bottom):
        row = height - bottom
        return dict(
            size=[1080, height],
            background="paper",
            fixed=[
                icon("emblem", 64, margin, 74),
                label("Tidefold", [152, margin - 1, 325, 74], "display", 55, 54),
                label(
                    "FIELD  NOTES     /     VOL.  01",
                    [520, margin + 12, 496, 50],
                    "sans",
                    24,
                    33,
                    "ink",
                    "right",
                ),
                rect(64, margin + 107, 952, 2),
                icon("arrow", 937, row + 20, 79),
                label("ON  FOOT", [64, row + 9, 175, 34], "sans", 22, 29, "rust"),
            ],
            slots={
                "headline": style([63, margin + 130, 954, 148], "display", 122, 108),
                "scene": dict(box=[64, margin + 309, 952, row - margin - 327], fit="cover"),
                "note": style([64, row + 44, 840, 67], "sans", 39, 47),
            },
        )

    return {
        "portrait": upright(1350, 53, 164),
        "square": upright(1080, 42, 151),
        "story": upright(1920, 237, 339),
        "landscape": dict(
            size=[1200, 628],
            background="paper",
            fixed=[
                icon("emblem", 44, 42, 62),
                label("Tidefold", [118, 41, 380, 65], "display", 47, 47),
                rect(46, 130, 492, 2),
                label("FIELD  NOTES     /     VOL.  01", [47, 146, 490, 43], "sans", 20, 29, "rust"),
                icon("arrow", 46, 511, 72),
            ],
            slots={
                "headline": style(
                    [44, 202, 516, 202], "display", 86, 72, lines=2, line_height=93, wrap=True
                ),
                "note": style([46, 419, 500, 73], "sans", 26, 27, lines=2, line_height=34, wrap=True),
                "scene": dict(box=[600, 0, 600, 628], fit="cover"),
            },
        ),
    }


def main():
    KIT.mkdir(exist_ok=True)
    EXAMPLES.mkdir(exist_ok=True)
    mark()
    arrow()
    scene()
    scene(True)
    # A second, independent brand brief for the one-time setup workflow.
    badge = Image.new("RGBA", (480, 480))
    pen = ImageDraw.Draw(badge)
    for step in range(12):
        a = math.pi * step / 6
        x, y = 240 + 146 * math.cos(a), 240 + 146 * math.sin(a)
        pen.ellipse((x - 78, y - 78, x + 78, y + 78), fill="#813726")
    pen.ellipse((151, 151, 329, 329), fill="#FAEDDA")
    pen.ellipse((183, 183, 297, 297), fill="#442139")
    badge.save(EXAMPLES / "vale.png")
    brief = dict(
        brand="Vale",
        logo="vale.png",
        scene="pines.png",
        headline="Into the hills.",
        note="A trail for two",
        series="THE   SUNDAY   CLUB",
        category="WALK   01",
        palette=dict(paper="#FAEDDA", ink="#442139", accent="#813726"),
        editable=["headline", "note"],
    )
    (EXAMPLES / "brief.json").write_text(json.dumps(brief, indent=2) + "\n", encoding="utf-8")
    spec = dict(
        schema=1,
        brand="Tidefold",
        palette=dict(ink=INK, paper=PAPER, rust=RUST),
        fonts=dict(display="fonts/DMSerifDisplay-Regular.ttf", sans="fonts/Lato-Bold.ttf"),
        fields={
            "headline": dict(type="text", default="The quiet coast.", max_chars=48),
            "note": dict(type="text", default="A slow walk by the sea", max_chars=62),
            "scene": dict(type="image", default="coast.png"),
        },
        layouts=layouts(),
    )
    (KIT / "brand.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    (EXAMPLES / "headline.json").write_text('{"headline":"Follow the tide."}\n', encoding="utf-8")
    (EXAMPLES / "trail.json").write_text(
        '{"scene":"pines.png","headline":"Meet the pines.","note":"A forest walk at first light"}\n',
        encoding="utf-8",
    )
    (EXAMPLES / "carousel.csv").write_text(
        "id,headline,note,scene\n"
        "cover,Follow the tide.,Start on the shore,\n"
        "second,Meet the pines.,Walk inland through the trees,pines.png\n"
        "third,The quiet coast.,Return to the lighthouse,\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
