"""Small stdio fixture, not an EffectCraft implementation or native proof."""

import json
import sys
from pathlib import Path

TOOL_NAMES = (
    "get_project",
    "get_comp",
    "doc_inspect",
    "command_run",
    "set_property",
    "save_project",
    "open_project",
    "render_frame",
    "run_script",
)
PROPS = {
    "command_run": {"id": {"type": "string"}, "params": {"type": "object"}},
    "set_property": {"layer": {}, "comp": {}, "path": {"type": "string"}, "value": {"type": "number"}},
    "get_comp": {"comp": {}},
    "open_project": {"path": {"type": "string"}},
    "save_project": {"path": {"type": "string"}},
    "render_frame": {
        "path": {"type": "string"},
        "comp": {},
        "time": {"type": "number"},
        "max_side": {"type": "integer"},
        "inline": {"type": "boolean"},
        "transparent": {"type": "boolean"},
    },
    "run_script": {"code": {"type": "string"}},
}
PROJECT = {
    "schema": 1,
    "items": {
        "1": {
            "id": 1,
            "name": "InteropAlpha",
            "kind": {
                "type": "Comp",
                "width": 320,
                "height": 200,
                "layers": [{"id": 2, "source": {"type": "Solid", "item": 3}}],
            },
        },
        "3": {"id": 3, "name": "Red Solid", "kind": {"type": "Solid", "width": 96, "height": 64, "color": [1, 0, 0]}},
    },
}
calls = 0
for line in sys.stdin:
    request = json.loads(line)
    if "id" not in request:
        continue
    method, params = request.get("method"), request.get("params", {})
    if method == "initialize":
        result = {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "effectcraft", "version": "fixture"},
        }
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": name,
                    "description": "EffectCraft protocol fixture",
                    "inputSchema": {"type": "object", "properties": PROPS.get(name, {}), "additionalProperties": False},
                }
                for name in TOOL_NAMES
            ]
        }
    elif method == "tools/call":
        calls += 1
        name, args = params["name"], params.get("arguments", {})
        payload = {"calls": calls, "items": [], "activeComp": 1}
        if name == "save_project":
            Path(args["path"]).write_text(json.dumps(PROJECT), encoding="utf-8")
            payload = {"path": args["path"], "dirty": False}
        elif name == "get_comp":
            payload = {
                "id": 1,
                "width": 320,
                "height": 200,
                "frameRate": 30,
                "duration": 1,
                "layers": [{"name": "Red Solid"}],
            }
        elif name == "command_run":
            payload = {"comp": 1} if args["id"] == "comp.new" else {"layer": 2}
        result = {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
    elif method == "ping":
        result = {}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)
