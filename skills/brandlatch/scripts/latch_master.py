"""An immutable-by-comparison RGB starting point. No implicit approval of brand rules."""

from __future__ import annotations

import re
from dataclasses import dataclass

from latch_core import (
    MAX_JSON,
    canonical,
    dimensions,
    image_data,
    keys,
    local,
    parse_json,
    pixel_id,
    png,
    pretty,
    read,
    require,
    sha,
)
from latch_run import MAX_OUTPUT, Sink, complete, stage


def digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


@dataclass(frozen=True)
class Master:
    image: object
    data: bytes
    record: dict

    @property
    def id(self):
        return self.record["master_id"]

    def emit(self, sink, prefix=""):
        sink.emit(prefix + "original.png", self.data, "MASTER_CHANGED")
        sink.emit(prefix + "master.json", pretty(self.record), "MASTER_CHANGED")


def snapshot(image, origin, source_hash, parent=None, encoded=None):
    dimensions(list(image.size))
    require(image.mode == "RGB", "IMAGE", "A master requires upright RGB pixels.")
    data = png(image) if encoded is None else encoded
    require(len(data) <= MAX_OUTPUT, "SIZE", "The encoded master exceeds the output limit.")
    require(
        origin in ("supplied", "gpt-image", "composed", "revision")
        and digest(source_hash)
        and ((origin == "revision" and digest(parent)) or (origin != "revision" and parent is None)),
        "MASTER_CHANGED",
        "Check the original source and parent record.",
    )
    meta = {
        "schema": "brandlatch-master-1",
        "origin": origin,
        "source_sha256": source_hash,
        "parent": parent,
        "size": list(image.size),
        "rgb": pixel_id(image),
        "png": sha(data),
    }
    return Master(image, data, {**meta, "master_id": sha(canonical(meta))})


def from_file(path, origin):
    require(
        origin in ("gpt-image", "supplied"), "OPTIONS", "Declare the original image source with --origin."
    )
    raw = read(path, label="original poster")
    return snapshot(image_data(raw, "original poster"), origin, sha(raw))


def open_master(path, expected):
    require(digest(expected), "WRONG_MASTER", "Supply the saved master ID with --expect.")
    root = complete(path, "master")
    if root.name in ("before", "after"):
        complete(root.parent, "parent revision")
    if root.parent.name == "masters":
        complete(root.parent.parent, "parent poster")
    record = keys(
        parse_json(read(local(root, "master.json"), MAX_JSON, "master record")),
        ("schema", "origin", "source_sha256", "parent", "size", "rgb", "png", "master_id"),
        where="master record",
    )
    require(
        record["master_id"] == expected,
        "WRONG_MASTER",
        "Select the original matching the trusted master ID.",
    )
    data = read(local(root, "original.png"), MAX_OUTPUT, "master PNG")
    require(
        sha(data) == record["png"], "MASTER_CHANGED", "The frozen poster changed. Restore its trusted copy."
    )
    image = image_data(data, "master PNG", exact=dimensions(record["size"]), png_only=True)
    frozen = snapshot(image, record["origin"], record["source_sha256"], record["parent"], data)
    require(frozen.id == expected, "MASTER_CHANGED", "The master no longer matches the saved ID.")
    audit = Sink(root, compare=True)
    frozen.emit(audit)
    audit.finish()
    return frozen


def freeze(opts):
    if opts.command == "freeze":
        master = from_file(opts.source, opts.origin)
        with stage(opts.out) as folder:
            master.emit(Sink(folder))
            open_master(folder, master.id)
    else:
        master = open_master(opts.master, opts.expect)
        if opts.source:
            require(
                sha(read(opts.source, MAX_OUTPUT, "original source")) == master.record["source_sha256"],
                "WRONG_SOURCE",
                "This source file differs from the one recorded at intake.",
            )
    return {
        "master": master.id,
        "size": list(master.image.size),
        "image": "original.png",
        "status": "frozen",
    }
