"""Admission for this candidate's self-contained static-solid .ecproj profile."""

from __future__ import annotations

import json
import math
import os
import re
import stat
from pathlib import Path

TICKS_PER_SECOND = 254016000000
ROOT_FIELDS = {"savedBy", "activeComp", "openComps", "schema", "settings", "items", "next_id", "render_queue"}
ITEM_FIELDS = {"id", "name", "label", "comment", "parent", "kind"}
COMP_FIELDS = {
    "type",
    "width",
    "height",
    "pixel_aspect",
    "frame_rate",
    "duration",
    "display_start",
    "background",
    "work_area",
    "layers",
    "markers",
    "shutter_angle",
    "shutter_phase",
    "motion_blur_samples",
    "motion_blur_adaptive_limit",
    "renderer",
    "hide_shy",
    "enable_motion_blur",
    "enable_frame_blending",
    "draft_3d",
    "preserve_frame_rate",
    "preserve_resolution",
    "poster_time",
    "global_light",
}
LAYER_FIELDS = {
    "id",
    "name",
    "source",
    "label",
    "comment",
    "start_time",
    "in_point",
    "out_point",
    "stretch",
    "switches",
    "blend_mode",
    "preserve_transparency",
    "track_matte",
    "parent",
    "markers",
    "auto_orient",
    "props",
}


def _closed(value, fields, label):
    if not isinstance(value, dict) or set(value) - fields:
        raise ValueError("unreviewed " + label + " fields in static-solid project")


def _finite(value, lower, upper, label, *, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(label + " must be finite numeric data")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(label + " must be finite numeric data")
    if integer and type(value) is not int:
        raise ValueError(label + " must be an integer")
    if not lower <= value <= upper:
        raise ValueError(label + " exceeds static-solid bounds")


def _vector(value, size, label, lower=-1e6, upper=1e6):
    if not isinstance(value, list) or len(value) != size:
        raise ValueError(label + " has an unreviewed shape")
    for part in value:
        _finite(part, lower, upper, label)


def _property(value, depth=0):
    if depth > 8:
        raise ValueError("property tree exceeds static-solid bounds")
    if isinstance(value, dict) and "children" in value:
        _closed(value, {"node", "uid", "match", "name", "kind", "enabled", "children"}, "property group")
        if value.get("node", "Group") != "Group" or value.get("kind") != {"kind": "Plain"}:
            raise ValueError("only plain static property groups are admitted")
        children = value["children"]
        if not isinstance(children, list) or len(children) > 32:
            raise ValueError("property group exceeds static-solid bounds")
        if value.get("match") not in {"layer", "masks", "effects", "transform", "materialOptions"}:
            raise ValueError("property group is outside static-solid profile")
        if value.get("match") in {"masks", "effects"} and children:
            raise ValueError("masks/effects are outside static-solid profile")
        for child in children:
            _property(child, depth + 1)
        return
    _closed(
        value,
        {
            "node",
            "uid",
            "match",
            "name",
            "value",
            "ui",
            "spatial",
            "hold_only",
            "three_d_only",
            "two_d_only",
            "shown_dims",
            "static_only",
            "keys",
            "expr",
        },
        "property",
    )
    if value.get("node", "Prop") != "Prop" or value.get("keys") or value.get("expr") is not None:
        raise ValueError("animated/expressed properties are outside static-solid profile")
    data = value.get("value")
    _closed(data, {"t", "v"}, "property value")
    kind, scalar = data.get("t"), data.get("v")
    if kind == "Bool":
        if type(scalar) is not bool:
            raise ValueError("Bool property must be boolean")
    elif kind == "Scalar":
        _finite(scalar, -1e6, 1e6, "property scalar")
    elif kind == "Enum":
        _finite(scalar, 0, 255, "property enum", integer=True)
    elif kind in {"Vec2", "Vec3", "Vec4"}:
        _vector(scalar, int(kind[-1]), "property vector")
    else:
        raise ValueError("only finite numeric/bool property values are admitted")
    ui = value.get("ui", {})
    _closed(ui, {"kind", "min", "max", "slider_min", "slider_max", "decimals", "options"}, "property UI")
    if ui.get("kind") not in {"Point", "Percent", "Angle", "Slider", "Checkbox", "Popup"}:
        raise ValueError("file/effect/unknown property UI is outside static-solid profile")
    if "options" in ui and (
        not isinstance(ui["options"], list)
        or len(ui["options"]) > 256
        or any(not isinstance(option, str) or len(option) > 128 for option in ui["options"])
    ):
        raise ValueError("property popup exceeds static-solid bounds")


def _settings(value):
    _closed(
        value,
        {
            "bit_depth",
            "linearize",
            "working_space",
            "blend_linear",
            "time_display",
            "frame_start",
            "audio_sample_rate",
            "gpu_acceleration",
            "color_engine",
            "hdr",
            "output_space",
            "working_gamma",
        },
        "project settings",
    )
    if (
        value.get("working_space") is not None
        or value.get("output_space") is not None
        or value.get("color_engine", "Adobe") != "Adobe"
        or value.get("bit_depth", "Bpc8") != "Bpc8"
        or value.get("hdr", "Clip") != "Clip"
    ):
        raise ValueError("external color profiles/OCIO and alternate render spaces are outside static-solid profile")
    for key in ("linearize", "blend_linear"):
        if value.get(key, False) is not False:
            raise ValueError("linear color transforms are outside this static-solid profile")
    if "working_gamma" in value:
        _finite(value["working_gamma"], 1, 5, "working gamma")


def _comp(kind, items):
    _closed(kind, COMP_FIELDS, "composition")
    if "pixel_aspect" in kind:
        _finite(kind["pixel_aspect"], 0.1, 10, "pixel aspect")
    if "frame_rate" in kind:
        fps = kind["frame_rate"]
        _closed(fps, {"num", "den"}, "frame rate")
        _finite(fps.get("num"), 1, 60000, "frame-rate numerator", integer=True)
        _finite(fps.get("den"), 1, 10000, "frame-rate denominator", integer=True)
        _finite(fps["num"] / fps["den"], 1, 60, "frame rate")
    for key in ("duration", "display_start", "poster_time"):
        if key in kind:
            _finite(kind[key], 0, 10 * TICKS_PER_SECOND, key, integer=True)
    if kind.get("markers"):
        raise ValueError("markers are outside static-solid profile")
    if "work_area" in kind:
        _vector(kind["work_area"], 2, "work area", 0, 10 * TICKS_PER_SECOND)
    if "background" in kind:
        _vector(kind["background"], 3, "background", 0, 1)
    for layer in kind.get("layers", []):
        _closed(layer, LAYER_FIELDS, "layer")
        source = layer.get("source")
        _closed(source, {"type", "item"}, "layer source")
        if (
            source.get("type") != "Solid"
            or type(source.get("item")) is not int
            or items.get(str(source["item"]), {}).get("kind", {}).get("type") != "Solid"
        ):
            raise ValueError("solid layer must reference an admitted solid item")
        if layer.get("parent") is not None or layer.get("track_matte") is not None or layer.get("markers"):
            raise ValueError("parent/matte/markers are outside static-solid profile")
        if layer.get("blend_mode", "Normal") != "Normal" or layer.get("auto_orient", "Off") != "Off":
            raise ValueError("only normal static solid blending is admitted")
        for key in ("start_time", "in_point", "out_point"):
            if key in layer:
                _finite(layer[key], 0, 10 * TICKS_PER_SECOND, key, integer=True)
        switches = layer.get("switches", {})
        _closed(
            switches,
            {
                "video",
                "audio",
                "solo",
                "locked",
                "shy",
                "collapse",
                "quality",
                "sampling",
                "effects",
                "frame_blend",
                "motion_blur",
                "adjustment",
                "three_d",
                "guide",
            },
            "layer switches",
        )
        if any(switches.get(key, False) is not False for key in ("motion_blur", "adjustment", "three_d")):
            raise ValueError("3D/animated/adjustment layers are outside static-solid profile")
        if "props" in layer:
            _property(layer["props"])
    if "global_light" in kind:
        _closed(kind["global_light"], {"angle", "altitude"}, "global light")
        for prop in kind["global_light"].values():
            _property(prop)


def validate_static_project(path: Path | bytes) -> dict:
    """Keep staged projects inside the documented solid/comp scope.

    Official root flags check command paths, not an OS-level sandbox around
    arbitrary nested footage/proxy/expression references in a project file.
    This candidate deliberately excludes those project features.
    """
    limit = 8 * 1024 * 1024
    if isinstance(path, bytes):
        raw = path
    else:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > limit:
                raise ValueError("static-solid project must be a regular file of at most 8 MiB")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                raw = stream.read(limit + 1)
        finally:
            os.close(descriptor)
    if len(raw) > limit:
        raise ValueError("static-solid project exceeds 8 MiB")

    def invalid_constant(value):
        raise ValueError("nonfinite project number: " + value)

    try:

        def object_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate project field: " + key)
                result[key] = value
            return result

        project = json.loads(raw.decode("utf-8"), parse_constant=invalid_constant, object_pairs_hook=object_pairs)
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("a bounded JSON .ecproj is required") from exc
    if not isinstance(project, dict) or not isinstance(project.get("items"), dict):
        raise ValueError("EffectCraft project must contain an items object")
    _closed(project, ROOT_FIELDS, "project")
    if "settings" in project:
        _settings(project["settings"])
    items = project["items"]
    if len(items) > 64 or project.get("render_queue"):
        raise ValueError("static-solid profile permits at most 64 items and no render queue")
    if "schema" in project and (type(project["schema"]) is not int or project["schema"] not in {1, 2}):
        raise ValueError("only reviewed project schema1/2 is admitted")
    for key, item in items.items():
        if not re.fullmatch(r"[1-9][0-9]{0,18}", key) or int(key) > (1 << 63) - 1 or not isinstance(item, dict):
            raise ValueError("project item identity is outside static-solid profile")
        if "id" in item and (type(item["id"]) is not int or item["id"] != int(key)):
            raise ValueError("project item identity differs from its map key")
        parent, seen = item.get("parent"), {int(key)}
        while parent is not None:
            target = items.get(str(parent))
            if (
                type(parent) is not int
                or parent in seen
                or not isinstance(target, dict)
                or not isinstance(target.get("kind"), dict)
                or target["kind"].get("type") != "Folder"
            ):
                raise ValueError("folder parent reference must be admitted and acyclic")
            seen.add(parent)
            parent = target.get("parent")
    comps = 0
    for item in items.values():
        _closed(item, ITEM_FIELDS, "item")
        kind = item.get("kind") if isinstance(item, dict) else None
        if not isinstance(kind, dict) or kind.get("type") not in {"Comp", "Solid", "Folder"}:
            raise ValueError("only composition, solid and folder items are admitted")
        if kind["type"] in {"Comp", "Solid"}:
            for dimension in ("width", "height"):
                value = kind.get(dimension)
                if type(value) is not int or not 1 <= value <= 1920:
                    raise ValueError("project geometry exceeds the static-solid profile")
        if kind["type"] == "Comp":
            _comp(kind, items)
            comps += 1
            layers = kind.get("layers", [])
            if not isinstance(layers, list) or len(layers) > 32:
                raise ValueError("composition layer count exceeds the static-solid profile")
            for layer in layers:
                source = layer.get("source") if isinstance(layer, dict) else None
                if not isinstance(source, dict) or source.get("type") != "Solid":
                    raise ValueError("only original solid layers are admitted by this candidate")
        elif kind["type"] == "Solid":
            _closed(kind, {"type", "color", "width", "height", "pixel_aspect"}, "solid")
            if "color" in kind:
                _vector(kind["color"], 3, "solid color", 0, 1)
        else:
            _closed(kind, {"type"}, "folder")
    pending = [(project, 0)]
    visited = 0
    while pending:
        value, depth = pending.pop()
        visited += 1
        if depth > 64 or visited > 50000:
            raise ValueError("project nesting exceeds the static-solid profile")
        if isinstance(value, dict):
            if value.get("proxy"):
                raise ValueError("proxy media is outside the static-solid profile")
            # EffectCraft Property serializes the optional Expression as `expr`.
            # GroupKind::Effect and ParamUi::File can carry indirect file inputs.
            if value.get("expr") not in (None, "", False) or value.get("expression") not in (None, "", False):
                raise ValueError("expressions are outside the static-solid profile")
            if value.get("kind") in ("Effect", "File"):
                raise ValueError("effects and file-backed parameters are outside the static-solid profile")
            if value.get("keys"):
                raise ValueError("keyframes are outside the static-solid profile")
            pending.extend((child, depth + 1) for child in value.values())
        elif isinstance(value, list):
            pending.extend((child, depth + 1) for child in value)
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError("nonfinite project numbers are outside static-solid profile")
        elif isinstance(value, str) and (
            value.startswith(("/", "\\", "file://")) or re.match(r"^[A-Za-z]:[\\/]", value)
        ):
            raise ValueError("external absolute references are outside the static-solid profile")
    return {"items": len(items), "compositions": comps, "self_contained_static_solid_profile": True}
