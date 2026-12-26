"""Construct a draft from one small brand brief, using the built-in four-layout family."""

from pathlib import Path

from latch_core import (
    ASSETS,
    MAX_JSON,
    folder,
    image_data,
    keys,
    local,
    parse_json,
    png,
    pretty,
    read,
    require,
    text_ok,
)


def selected(value, options, label):
    require(
        isinstance(value, list)
        and value
        and all(isinstance(v, str) and v in options for v in value)
        and len(value) == len(set(value)),
        "BRIEF",
        f"Choose distinct {label} from {', '.join(options)}.",
    )
    return value


def starter(path, sink):
    base = folder(Path(path).parent, "brand brief folder")
    brief = parse_json(read(path, MAX_JSON, "brand brief"))
    keys(
        brief,
        ("brand", "logo", "scene", "headline", "note", "series", "category", "palette", "editable"),
        ("fonts", "logo_mode", "layouts"),
        "brand brief",
    )
    for key in ("brand", "headline", "note", "series", "category"):
        text_ok(brief[key], 100, key)
    mode = brief.get("logo_mode", "mark")
    require(
        mode in ("mark", "wordmark"), "BRIEF", "Choose a symbol with a brand name, or a complete wordmark."
    )
    palette = keys(brief["palette"], ("ink", "paper", "accent"), where="palette")
    spec = parse_json(read(ASSETS / "tidefold" / "brand.json", MAX_JSON))
    spec["brand"] = brief["brand"]
    spec["palette"] = {key: palette[key] for key in ("ink", "paper", "accent")}
    layouts = selected(brief.get("layouts", list(spec["layouts"])), spec["layouts"], "formats")
    editable = selected(brief["editable"], spec["fields"], "editable fields")
    spec["layouts"] = {name: spec["layouts"][name] for name in layouts}
    # Only copy designated artwork. Normalizing it removes source metadata in the new kit.
    for key in ("logo", "scene"):
        source = local(base, brief[key])
        require(source.suffix.lower() in (".png", ".jpg", ".jpeg"), "IMAGE", "Use a PNG or JPEG.")
        im = image_data(read(source, label=key), key, alpha=(key == "logo"))
        if key == "logo" and im.mode == "RGBA":
            require(im.getchannel("A").getbbox() is not None, "IMAGE", "The logo is fully transparent.")
        sink.emit(key + ".png", png(im))
    for key, value in spec["fields"].items():
        value["default"] = "scene.png" if key == "scene" else brief[key]
        value["editable"] = key in editable

    if "fonts" in brief:
        fonts = keys(brief["fonts"], ("display", "sans"), where="fonts")
        for key, filename in fonts.items():
            path = local(base, filename)
            require(path.suffix.lower() in (".ttf", ".otf"), "FONT", "Choose static TTF or OTF fonts.")
            dest = "fonts/" + key + path.suffix.lower()
            sink.emit(dest, read(path, 12 * 1024 * 1024, key + " font"))
            spec["fonts"][key] = dest
    else:
        for file in [*spec["fonts"].values(), "fonts/DMSerifDisplay-OFL.txt", "fonts/Lato-OFL.txt"]:
            sink.emit(file, read(ASSETS / file))
    for name, layout in spec["layouts"].items():
        items = layout["fixed"]
        logo, title = items[:2]
        logo["image"] = "logo.png"
        if mode == "wordmark":
            logo["box"][2] = 475 if name == "landscape" else 420
            logo["focus"] = [0, 50]
        else:
            title["text"] = brief["brand"]
        if name == "landscape":
            rule, series, _ = items[2:]
            category = dict(
                type="text",
                text=brief["category"],
                font="sans",
                size=21,
                color="accent",
                box=[46, 511, 485, 69],
                baseline=45,
            )
        else:
            series, rule, _, category = items[2:]
            category["text"] = brief["category"]
            category["color"] = "accent"
            category["box"][2] = 952
            layout["slots"]["note"]["box"][2] = 952
        series["text"] = brief["series"]
        series["color"] = "accent"
        layout["fixed"] = [logo] + ([title] if mode == "mark" else []) + [series, rule, category]
    sink.emit("brand.json", pretty(spec))
