"""Create a documentation plate from the actual verified fictional demo."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parents[1] / "skills/brandlatch/assets/fonts"
DARK, LIGHT, LIME = "#0D3734", "#F7F6ED", "#D6F6AB"


def plate(demo):
    report = json.loads((demo / "headline/receipt.json").read_text("utf-8"))
    item = next(r for r in report["images"] if r["layout"] == "portrait")
    assert list(item["fields"]) == ["headline"] and item["outside"] == 0
    with (
        Image.open(demo / "headline" / item["before"]) as a,
        Image.open(demo / "headline" / item["output"]) as b,
    ):
        old, new = a.copy(), b.copy()
    x, y, w, h = item["fields"]["headline"]["box"]
    check = old.copy()
    check.paste(new.crop((x, y, x + w, y + h)), (x, y))
    assert check.tobytes() == new.tobytes()
    assert old.tobytes() != new.tobytes()
    board = Image.new("RGB", (1320, 950), DARK)
    pen = ImageDraw.Draw(board)

    def typeface(px, title=False):
        return ImageFont.truetype(
            str(FONTS / ("DMSerifDisplay-Regular.ttf" if title else "Lato-Bold.ttf")), px
        )

    def label(pos, text, px=24, fill=LIGHT, anchor="lm", title=False):
        pen.text(pos, text, font=typeface(px, title), fill=fill, anchor=anchor)

    label((52, 60), "BrandLatch", 51, title=True)
    label((1268, 62), "ONE HEADLINE EDIT   /   PORTRAIT", 21, LIME, "rm")
    pen.line((52, 117, 1268, 117), fill="#6A8A80", width=2)
    for i, im in enumerate([old, new]):
        left = 52 + 624 * i
        label((left, 159), "BEFORE" if not i else "AFTER", 22, LIME)
        board.paste(im.resize((592, 740), Image.Resampling.LANCZOS), (left, 189))
    label((1268, 158), "0 changed pixels outside the headline", 24, LIGHT, "rm")
    return board


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("demo", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    image = plate(args.demo)
    with args.out.open("xb") as target:
        image.save(target, format="PNG")
