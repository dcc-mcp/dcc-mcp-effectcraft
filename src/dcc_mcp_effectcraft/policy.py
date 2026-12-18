"""Reviewed EffectCraft workflow policy, independent from the live tool catalog."""

from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass
from typing import Any

from .project import TICKS_PER_SECOND
from .workspace import logical_name, require_publication_support

READ_TOOLS = frozenset({"command_list", "describe_command", "get_state", "get_project", "get_comp", "doc_inspect"})
REVIEWED_TOOLS = READ_TOOLS | {"command_run", "set_property", "open_project", "save_project", "render_frame"}
MAX_JSON_BYTES = 1024 * 1024


@dataclass(frozen=True)
class PreparedCall:
    arguments: dict
    publication: str | None = None


def _number(value, minimum, maximum, label, *, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(label + " must be a finite number")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(label + " must be a finite number")
    if integer and not isinstance(value, int):
        raise ValueError(label + " must be an integer")
    if not minimum <= value <= maximum:
        raise ValueError(label + " exceeds this bounded workflow")


def _name(value, label="name"):
    if not isinstance(value, str) or not 1 <= len(value) <= 128 or any(ord(char) < 32 for char in value):
        raise ValueError(label + " must be a bounded nonempty string")


def _selector(value):
    if isinstance(value, int) and not isinstance(value, bool) and 0 < value <= (1 << 63) - 1:
        return
    _name(value, "composition/layer selector")


def _keys(arguments, allowed):
    if set(arguments) - set(allowed):
        raise ValueError("arguments outside the reviewed EffectCraft workflow")


def _snapped_duration(duration, fps):
    # EffectCraft 0.16.0 FrameRate::from_f64, Tick::from_seconds_f64 and
    # snap_nearest use standard rational rates, integer ticks and ties down.
    rates = ((24000, 1001), (24, 1), (25, 1), (30000, 1001), (30, 1), (48, 1), (50, 1), (60000, 1001), (60, 1))
    num, den = next(
        ((num, den) for num, den in rates if abs(num / den - fps) < 0.005),
        (math.floor(fps * 1000 + 0.5), 1000),
    )
    ticks = math.floor(duration * TICKS_PER_SECOND + 0.5)
    frame = ticks * num // (TICKS_PER_SECOND * den)
    start = (frame * TICKS_PER_SECOND * den + num - 1) // num
    end = ((frame + 1) * TICKS_PER_SECOND * den + num - 1) // num
    snapped = start if ticks - start <= end - ticks else end
    return max(snapped, TICKS_PER_SECOND * den // num) / TICKS_PER_SECOND


def _command(arguments):
    _keys(arguments, {"id", "params"})
    identifier = arguments.get("id")
    params = arguments.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("command params must be an object")
    if identifier == "comp.new":
        _keys(params, {"name", "width", "height", "frameRate", "duration"})
        arguments["params"] = params
        for key, default in {"width": 320, "height": 320, "frameRate": 30, "duration": 1}.items():
            params.setdefault(key, default)
        for key in ("width", "height"):
            _number(params.get(key, 320), 4, 1920, key, integer=True)
        _number(params.get("frameRate", 30), 1, 60, "frameRate")
        _number(params.get("duration", 1), 0.1, 10, "duration")
        effective_duration = _snapped_duration(params["duration"], params["frameRate"])
        _number(effective_duration, 0.1, 10, "frame-snapped duration")
    elif identifier == "layer.newSolid":
        _keys(params, {"name", "width", "height", "color"})
        for key in ("width", "height"):
            if key in params:
                _number(params[key], 1, 1920, key, integer=True)
        if "color" in params:
            color = params["color"]
            if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                raise ValueError("solid color must be #rrggbb")
    else:
        raise ValueError("command_run permits only comp.new and layer.newSolid")
    if "name" in params:
        _name(params["name"])


def prepare_call(name: str, arguments: dict[str, Any], workspace, staged: set[str]) -> PreparedCall:
    """Admit a bounded call before native startup; live schema validation follows."""
    if name not in REVIEWED_TOOLS:
        raise ValueError("tool is outside this adapter's reviewed EffectCraft workflow")
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be a JSON object")
    if len(json.dumps(arguments, allow_nan=False).encode()) > MAX_JSON_BYTES:
        raise ValueError("arguments exceed 1 MiB")
    args = copy.deepcopy(arguments)
    if name in READ_TOOLS:
        if name in {"get_state", "get_project", "doc_inspect"}:
            _keys(args, set())
        elif name == "get_comp":
            _keys(args, {"comp"})
            if "comp" in args:
                _selector(args["comp"])
        elif name == "command_list":
            _keys(args, {"filter", "enabled_only", "schemas"})
            if "filter" in args:
                _name(args["filter"], "filter")
        else:
            _keys(args, {"command", "id"})
        return PreparedCall(args)
    require_publication_support()
    if name == "command_run":
        _command(args)
    elif name == "set_property":
        _keys(args, {"layer", "comp", "path", "value"})
        if args.get("path") != "transform/opacity":
            raise ValueError("set_property currently permits only static transform/opacity")
        _selector(args.get("layer"))
        if "comp" in args:
            _selector(args["comp"])
        _number(args.get("value"), 0, 100, "opacity")
    else:
        filename = logical_name(args.get("path"))
        path = workspace.path(filename)
        if name == "open_project":
            _keys(args, {"path"})
            if filename not in staged or not path.is_file() or path.is_symlink():
                raise ValueError("open_project requires an explicitly staged .ecproj")
        else:
            if path.exists() or path.is_symlink() or (workspace.root / filename).exists():
                raise FileExistsError("save/render never overwrite an existing artifact")
            if name == "save_project":
                _keys(args, {"path"})
                if not filename.lower().endswith(".ecproj"):
                    raise ValueError("save_project requires a new .ecproj basename")
            elif name == "render_frame":
                _keys(args, {"path", "comp", "time", "max_side", "inline", "transparent"})
                if not filename.lower().endswith(".png"):
                    raise ValueError("render_frame requires a new .png basename")
                if "comp" in args:
                    _selector(args["comp"])
                _number(args.get("time", 0), 0, 10, "render time")
                _number(args.get("max_side", 512), 4, 1024, "max_side", integer=True)
                if args.get("inline", False) is not False:
                    raise ValueError("render_frame only returns metadata and a published PNG")
                if "transparent" in args and type(args["transparent"]) is not bool:
                    raise ValueError("transparent must be boolean")
                args["inline"] = False
                args.setdefault("max_side", 512)
            args["path"] = str(path)
            return PreparedCall(args, filename)
        if not filename.lower().endswith(".ecproj"):
            raise ValueError("only staged .ecproj files can be opened")
        args["path"] = str(path)
    return PreparedCall(args)
