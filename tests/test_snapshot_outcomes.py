import hashlib
import os
from types import SimpleNamespace

import pytest

from dcc_mcp_effectcraft import native, server
from dcc_mcp_effectcraft.policy import PreparedCall
from dcc_mcp_effectcraft.sdk import NativeOutcomeUnknown
from dcc_mcp_effectcraft.workspace import Workspace


@pytest.mark.skipif(os.name != "posix", reason="native descriptor snapshot contract is POSIX-only")
def test_publication_uses_exact_admitted_snapshot_not_a_reopened_source(tmp_path):
    workspace = Workspace(tmp_path)
    workspace.path("result.ecproj").write_bytes(b"admitted")
    snapshot = workspace.read_private("result.ecproj")
    workspace.path("result.ecproj").write_bytes(b"changed")
    receipt = workspace.publish_snapshot("result.ecproj", snapshot)
    assert (tmp_path / "result.ecproj").read_bytes() == b"admitted"
    assert receipt["sha256"] == hashlib.sha256(b"admitted").hexdigest()
    with pytest.raises(FileExistsError):
        workspace.publish_snapshot("result.ecproj", snapshot)


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX no-follow/nonblocking descriptors")
def test_snapshot_refuses_fifo_link_and_size_bound_without_blocking(tmp_path):
    workspace = Workspace(tmp_path)
    os.mkfifo(workspace.path("pipe"))
    with pytest.raises(ValueError):
        workspace.read_private("pipe")
    workspace.path("data").write_bytes(b"12345")
    with pytest.raises(ValueError):
        workspace.read_private("data", limit=4)
    workspace.path("link").symlink_to(workspace.path("data"))
    with pytest.raises(OSError):
        workspace.read_private("link")


def test_completed_native_write_with_invalid_artifact_is_unknown_and_preserves_raw(monkeypatch):
    raw = {"isError": False, "content": [{"type": "text", "text": '{"saved":true}'}]}
    invalidated, published, calls = [], [], []
    instance = native.EffectCraftNativeSession.__new__(native.EffectCraftNativeSession)
    instance._staged = set()
    instance.workspace = SimpleNamespace(
        read_private=lambda *_args, **_kwargs: b"{}", publish_snapshot=lambda *_args: published.append(True)
    )
    instance.client = SimpleNamespace(call=lambda *args: (calls.append(args), raw)[1], invalidate=invalidated.append)
    monkeypatch.setattr(native, "prepare_call", lambda *_args: PreparedCall({"path": "ignored"}, "bad.ecproj"))
    with pytest.raises(NativeOutcomeUnknown) as error:
        instance._call("save_project", {})
    assert len(calls) == 1 and not published and invalidated
    assert error.value.native_result is raw


def test_core_error_envelope_keeps_unknown_outcome_and_native_packet():
    raw = {"content": [{"type": "text", "text": '{"saved":true}'}]}

    def fail(*_args):
        exc = NativeOutcomeUnknown("publication uncertain")
        exc.native_result = raw
        raise exc

    token = server.active_server.set(SimpleNamespace(native=SimpleNamespace(call=fail)))
    try:
        result = server.dispatch("native_call", name="save_project")
    finally:
        server.active_server.reset(token)
    assert result["success"] is False and result["error"] == "native_outcome_unknown"
    assert result["_meta"]["dcc.native_outcome"] == {
        "outcome": "unknown",
        "replay_allowed": False,
        "native_result": raw,
        "failure_evidence_index": None,
        "rejection_reason": None,
    }
