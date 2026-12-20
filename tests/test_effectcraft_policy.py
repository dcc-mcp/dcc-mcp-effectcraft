import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from dcc_mcp_effectcraft.native import EffectCraftNativeSession
from dcc_mcp_effectcraft.policy import prepare_call
from dcc_mcp_effectcraft.project import validate_static_project


@pytest.fixture
def effect_session(tmp_path):
    session = EffectCraftNativeSession(cli=sys.executable, workspace=tmp_path)
    session.client.config = replace(
        session.client.config, args=(str(Path(__file__).parent / "effectcraft_fake_peer.py"),)
    )
    yield session
    session.close()


def test_effect_launch_has_empty_cpu_roots_and_no_desktop_attach(tmp_path):
    session = EffectCraftNativeSession(cli=sys.executable, workspace=tmp_path)
    assert session.client.config.product == "effectcraft"
    args = session.client.config.args
    assert args[0:2] == ("mcp", "--empty")
    assert {"--bridge", "--gpu", "--autosave", "--headless"}.isdisjoint(args)
    assert args[2:] == (
        "--automation-read-root",
        str(session.workspace.private),
        "--automation-write-root",
        str(session.workspace.private),
    )
    session.close()


def test_effect_uses_shared_sdk_and_live_discovery_without_full_execution_authority(effect_session):
    tools = effect_session.list_tools()
    assert effect_session.server_info["name"] == "effectcraft"
    assert not next(tool for tool in tools if tool["name"] == "run_script")["adapter_callable"]
    first = effect_session.call("get_project")
    second = effect_session.call("get_project")
    assert json.loads(first["native"]["content"][0]["text"])["calls"] == 1
    assert json.loads(second["native"]["content"][0]["text"])["calls"] == 2
    with pytest.raises(ValueError, match="reviewed"):
        effect_session.call("run_script", {"code": "anything"})


@pytest.mark.parametrize(
    "name,args",
    [
        ("command_run", {"id": "file.import", "params": {"paths": ["/outside"]}}),
        ("command_run", {"id": "comp.new", "params": {"width": True}}),
        ("command_run", {"id": "comp.new", "params": {"width": 10**400}}),
        ("command_run", {"id": "comp.new", "params": {"duration": 60}}),
        ("command_run", {"id": "layer.newSolid", "params": {"color": "url(external)"}}),
        ("set_property", {"layer": 1, "path": "transform/opacity", "expression": "remote"}),
        ("set_property", {"layer": 1, "path": "transform/position", "value": 50}),
        ("set_property", {"layer": 1, "path": "transform/opacity", "value": 101}),
        ("save_project", {"path": "../escape.ecproj"}),
        ("save_project", {"path": "file.png"}),
        ("open_project", {"new": True}),
        ("open_project", {"path": "not-staged.ecproj"}),
        ("render_frame", {"path": "frame.png", "inline": True}),
        ("render_frame", {"path": "frame.png", "max_side": 0}),
        ("render_frame", {"path": "frame.png", "max_side": 4000}),
        ("render_frame", {"path": "frame.png", "time": -1}),
    ],
)
def test_product_policy_rejects_escape_and_unbounded_work_before_native_spawn(effect_session, monkeypatch, name, args):
    monkeypatch.setattr("dcc_mcp_effectcraft.policy.require_publication_support", lambda: None)
    with pytest.raises((ValueError, TypeError)):
        effect_session.call(name, args)
    assert effect_session.state == "new"


def test_render_receipt_rewrites_only_logical_path_and_disables_inline(effect_session, monkeypatch):
    monkeypatch.setattr("dcc_mcp_effectcraft.policy.require_publication_support", lambda: None)
    prepared = prepare_call(
        "render_frame",
        {"path": "alpha.png", "time": 0, "transparent": True, "max_side": 320},
        effect_session.workspace,
        set(),
    )
    assert prepared.publication == "alpha.png"
    assert prepared.arguments["path"] == str(effect_session.workspace.private / "alpha.png")
    assert prepared.arguments["inline"] is False


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific mutation gate")
def test_windows_mutation_fails_before_effect_cli_spawn(effect_session):
    with pytest.raises(RuntimeError, match="POSIX"):
        effect_session.call("command_run", {"id": "comp.new"})
    assert effect_session.state == "new"


def test_comp_defaults_are_forwarded_without_mutating_caller(effect_session, monkeypatch):
    monkeypatch.setattr("dcc_mcp_effectcraft.policy.require_publication_support", lambda: None)
    arguments = {"id": "comp.new"}
    result = prepare_call("command_run", arguments, effect_session.workspace, set())
    assert result.arguments["params"] == {"width": 320, "height": 320, "frameRate": 30, "duration": 1}
    assert arguments == {"id": "comp.new"}


@pytest.mark.parametrize("fps", [29.97, 23.976, 29.969])
def test_frame_snapping_cannot_cross_ten_second_limit(effect_session, monkeypatch, fps):
    monkeypatch.setattr("dcc_mcp_effectcraft.policy.require_publication_support", lambda: None)
    with pytest.raises(ValueError, match="frame-snapped duration"):
        effect_session.call("command_run", {"id": "comp.new", "params": {"frameRate": fps, "duration": 10}})
    assert effect_session.state == "new"


@pytest.mark.parametrize("fps", [30, 60, 59.94, 59.941])
def test_frame_snapping_within_limit_remains_admitted(effect_session, monkeypatch, fps):
    monkeypatch.setattr("dcc_mcp_effectcraft.policy.require_publication_support", lambda: None)
    arguments = {"id": "comp.new", "params": {"frameRate": fps, "duration": 10}}
    assert prepare_call("command_run", arguments, effect_session.workspace, set()).arguments["params"]["duration"] == 10


def test_original_qualification_comp_inputs_are_preserved(effect_session, monkeypatch):
    monkeypatch.setattr("dcc_mcp_effectcraft.policy.require_publication_support", lambda: None)
    arguments = {"id": "comp.new", "params": {"width": 320, "height": 200, "frameRate": 30, "duration": 1}}
    assert prepare_call("command_run", arguments, effect_session.workspace, set()).arguments == arguments


def project():
    return {
        "schema": 1,
        "items": {
            "1": {
                "kind": {
                    "type": "Comp",
                    "width": 320,
                    "height": 200,
                    "layers": [{"source": {"type": "Solid", "item": 2}}],
                }
            },
            "2": {"kind": {"type": "Solid", "width": 96, "height": 64}},
        },
    }


def test_static_project_admission_is_explicit_not_a_general_ecproj_parser(tmp_path):
    path = tmp_path / "original.ecproj"
    path.write_text(json.dumps(project()), encoding="utf-8")
    assert validate_static_project(path)["compositions"] == 1


@pytest.mark.parametrize(
    "change", ["footage", "proxy", "expression", "expr", "effect", "file_ui", "keys", "absolute", "oversized", "queue"]
)
def test_project_rejects_nested_external_features_before_open(tmp_path, change):
    data = project()
    if change == "footage":
        data["items"]["2"]["kind"] = {"type": "Footage", "path": "/outside/secret.png"}
    elif change == "proxy":
        data["items"]["1"]["proxy"] = {"path": "remote.png"}
    elif change == "expression":
        data["items"]["1"]["expression"] = "file()"
    elif change == "expr":
        data["items"]["1"]["expr"] = {"enabled": True, "text": "file()"}
    elif change == "effect":
        data["items"]["1"]["props"] = {"kind": {"kind": "Effect", "effect": "lut"}}
    elif change == "file_ui":
        data["items"]["1"]["props"] = {"ui": {"kind": "File", "filters": ["cube"]}}
    elif change == "keys":
        data["items"]["1"]["keys"] = [{"time": 0, "value": 12}]
    elif change == "absolute":
        data["metadata"] = "C:/outside/secret.png"
    elif change == "oversized":
        data["items"]["1"]["kind"]["width"] = 30000
    else:
        data["render_queue"] = [{"path": "outside.mp4"}]
    path = tmp_path / "unadmitted.ecproj"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        validate_static_project(path)


def test_closed_session_rejects_staging_before_copy(effect_session):
    effect_session.close()
    with pytest.raises(RuntimeError, match="closed"):
        effect_session.stage_input("not-read.ecproj")


@pytest.mark.skipif(os.name != "posix", reason="POSIX publication/staging required")
def test_native_project_save_receipt_can_stage_and_reopen_in_fresh_session(effect_session, tmp_path):
    receipt = effect_session.call("save_project", {"path": "saved.ecproj"})["published"]
    effect_session.close()
    fresh_dir = tmp_path / "fresh"
    fresh_dir.mkdir()
    fresh = EffectCraftNativeSession(cli=sys.executable, workspace=fresh_dir)
    fresh.client.config = replace(fresh.client.config, args=(str(Path(__file__).parent / "effectcraft_fake_peer.py"),))
    try:
        staged = fresh.stage_input(receipt["path"])
        assert staged["sha256"] == receipt["sha256"]
        assert staged["project_admission"]["self_contained_static_solid_profile"]
        assert fresh.call("open_project", {"path": "saved.ecproj"})["ok"]
    finally:
        fresh.close()


@pytest.mark.skipif(os.name != "posix", reason="requires real POSIX publication, no Windows gate bypass")
def test_same_output_calls_are_atomic_across_preflight_native_and_publication(effect_session, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor, TimeoutError

    native_entered, release_native, second_started = threading.Event(), threading.Event(), threading.Event()
    native_calls = []

    def fake_native_call(name, arguments):
        native_calls.append(name)
        if len(native_calls) > 1:
            raise RuntimeError("second native write escaped the product operation lock")
        native_entered.set()
        assert release_native.wait(3)
        Path(arguments["path"]).write_text(json.dumps(project()), encoding="utf-8")
        return {"isError": False, "content": [{"type": "text", "text": "{}"}]}

    monkeypatch.setattr(effect_session.client, "call", fake_native_call)

    def second_call():
        second_started.set()
        return effect_session.call("save_project", {"path": "once.ecproj"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(effect_session.call, "save_project", {"path": "once.ecproj"})
        assert native_entered.wait(3)
        second = pool.submit(second_call)
        assert second_started.wait(3)
        try:
            with pytest.raises(TimeoutError):
                second.result(timeout=0.1)
        finally:
            release_native.set()
        assert first.result(timeout=3)["published"]["bytes"] == len(json.dumps(project()).encode())
        with pytest.raises(FileExistsError):
            second.result(timeout=3)
    assert native_calls == ["save_project"]
