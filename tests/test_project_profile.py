import json
from pathlib import Path

import pytest

from dcc_mcp_effectcraft.project import TICKS_PER_SECOND, validate_static_project

FIXTURE = Path(__file__).parent / "fixtures/static-alpha.ecproj"


def test_exact_previously_authored_native_project_is_still_admitted():
    result = validate_static_project(FIXTURE)
    assert result == {"items": 3, "compositions": 1, "self_contained_static_solid_profile": True}


@pytest.mark.parametrize(
    "variant",
    [
        "root_resource",
        "relative_lut",
        "ocio",
        "working_space",
        "output_space",
        "nonfinite",
        "unknown_item",
        "unknown_comp",
        "unknown_layer",
        "missing_solid",
        "source_extra",
        "fps_zero",
        "fps_high",
        "duration",
        "numeric_property",
        "string_property",
        "ui_file",
        "mask",
        "effect",
        "parent_cycle",
        "schema",
        "wrong_id",
    ],
)
def test_closed_static_profile_rejects_external_or_unbounded_capabilities(variant):
    data = json.loads(FIXTURE.read_text())
    comp = data["items"]["1"]["kind"]
    layer = comp["layers"][0]
    prop = layer["props"]["children"][2]["children"][-1]
    if variant == "root_resource":
        data["resources"] = {"config": "relative.ocio"}
    elif variant == "relative_lut":
        data["settings"]["lut"] = "../../outside.cube"
    elif variant == "ocio":
        data["settings"]["color_engine"] = "OCIO"
    elif variant in {"working_space", "output_space"}:
        data["settings"][variant] = "external-profile.icc"
    elif variant == "nonfinite":
        return reject(FIXTURE.read_bytes().replace(b"50.0", b"1e400", 1))
    elif variant == "unknown_item":
        data["items"]["3"]["proxySource"] = "outside.png"
    elif variant == "unknown_comp":
        comp["renderer_path"] = "outside.plugin"
    elif variant == "unknown_layer":
        layer["script"] = "anything"
    elif variant == "missing_solid":
        layer["source"]["item"] = 999
    elif variant == "source_extra":
        layer["source"]["file"] = "outside.png"
    elif variant == "fps_zero":
        comp["frame_rate"]["den"] = 0
    elif variant == "fps_high":
        comp["frame_rate"]["num"] = 1000
    elif variant == "duration":
        comp["duration"] = 11 * TICKS_PER_SECOND
    elif variant == "numeric_property":
        prop["value"]["v"] = 1e100
    elif variant == "string_property":
        prop["value"] = {"t": "String", "v": "relative.ocio"}
    elif variant == "ui_file":
        prop["ui"] = {"kind": "File", "path": "relative.cube"}
    elif variant == "mask":
        layer["props"]["children"][0]["children"] = [prop]
    elif variant == "effect":
        layer["props"]["children"][1]["children"] = [prop]
    elif variant == "parent_cycle":
        data["items"]["2"]["parent"] = 2
    elif variant == "schema":
        data["schema"] = 999
    else:
        data["items"]["3"]["id"] = 17
    reject(json.dumps(data).encode())


def reject(raw):
    with pytest.raises(ValueError):
        validate_static_project(raw)


def test_duplicate_and_nonfinite_numeric_json_are_not_a_profile():
    reject(b'{"items":{},"items":{}}')
    reject(b'{"items":{},"next_id":1e400}')
