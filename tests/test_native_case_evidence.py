import json
from types import SimpleNamespace

import pytest

from scripts import native_acceptance as proof


@pytest.mark.parametrize("matches", [True, False])
def test_adapter_source_identity_is_checked_against_script_checkout(monkeypatch, matches):
    expected = "a" * 40

    def checkout(command, **kwargs):
        assert command == ["git", "-C", str(proof.Path(proof.__file__).resolve().parents[1]), "rev-parse", "HEAD"]
        return (expected if matches else "b" * 40) + "\n"

    monkeypatch.setattr(proof.subprocess, "check_output", checkout)
    if matches:
        assert proof.validate_adapter_source(expected) == expected
    else:
        with pytest.raises(ValueError, match="differs from tested checkout"):
            proof.validate_adapter_source(expected)


def test_fixed_release_provenance_checks_source_before_native(monkeypatch, tmp_path):
    cli = tmp_path / "never-executed.fixture"
    cli.write_bytes(b"inert binary hash fixture")
    receipt = {
        **proof.PROFILE,
        "repository": "storytold/effectcraft",
        "tag": "v0.16.0",
        "source_commit": "9581b53c3f8945683252af0eb5fac79e0e43aed4",
        "cli_sha256": proof.CLI_SHA256,
        "cli_bytes": proof.CLI_BYTES,
        "license_mit_sha256": proof.LICENSES["LICENSE-MIT"],
        "license_apache_sha256": proof.LICENSES["LICENSE-APACHE"],
        "notice_sha256": proof.LICENSES["NOTICE"],
    }
    stub_cli = SimpleNamespace(stat=lambda: SimpleNamespace(st_size=proof.CLI_BYTES))
    monkeypatch.setattr(proof, "digest", lambda _: proof.CLI_SHA256)
    proof.validate_runtime_provenance(receipt, stub_cli)
    for field in (
        "repository",
        "tag",
        "source_commit",
        "cli_sha256",
        "cli_bytes",
        "archive_sha256",
        "checksum_file_sha256",
        "license_mit_sha256",
        "license_apache_sha256",
        "notice_sha256",
    ):
        changed = dict(receipt, **{field: "unreviewed"})
        with pytest.raises(ValueError):
            proof.validate_runtime_provenance(changed, stub_cli)


@pytest.mark.parametrize("mode", ["native_error", "mcp_error", "cleanup_error"])
def test_failed_phase_retains_attempt_raw_result_and_original_error(monkeypatch, tmp_path, mode):
    import dcc_mcp_effectcraft as effectcraft

    native_error = {"isError": True, "content": [{"type": "text", "text": "native fixture refusal"}]}

    class Client:
        def __init__(self, _):
            self.counter = 0

        def call(self, name, arguments):
            self.counter += 1
            if name == "native_tools":
                return {"server_info": {"name": "effectcraft"}, "tools": []}
            if arguments["arguments"]["id"] == "comp.new":
                return {
                    "ok": True,
                    "outcome": "completed",
                    "native": {"content": [{"type": "text", "text": json.dumps({"comp": 1})}]},
                }
            if mode == "mcp_error":
                raise RuntimeError(native_error)
            return {"ok": False, "outcome": "completed", "native": native_error}

    class Server:
        def __init__(self, **_):
            self.native = SimpleNamespace(state="ready", server_info={"name": "effectcraft"})
            self.input_receipts, self.instance_id = [], None

        def start(self, **_):
            return SimpleNamespace(port=None, mcp_url=lambda: "fixture://not-network")

        def stop(self):
            self.native.state = "closed"
            if mode == "cleanup_error":
                raise RuntimeError("independent cleanup failure")

    monkeypatch.setattr(proof, "McpClient", Client)
    monkeypatch.setattr(effectcraft, "EffectCraftMcpServer", Server)
    monkeypatch.setattr(proof, "initialize", lambda *_: lambda suffix: suffix)
    report = {"checks": []}
    with pytest.raises((RuntimeError, ValueError)) as caught:
        proof.effect_phase(SimpleNamespace(effectcraft_cli="inert.fixture"), tmp_path / "phase", {}, True, report)
    (phase,) = report["effectcraft_phases"]
    assert phase["passed"] is False
    assert len(phase["calls"]) == 2
    assert phase["calls"][0]["result"]["ok"] is True
    failed = phase["calls"][1]
    if mode == "mcp_error":
        assert failed["error"]["mcp_response"] == native_error
    else:
        assert failed["result"]["native"] == native_error
        assert "did not complete" in str(caught.value)
    if mode == "cleanup_error":
        assert phase["cleanup_error"]["message"] == "independent cleanup failure"
        assert "independent cleanup failure" not in str(caught.value)


def test_case_asset_sync_uses_actual_core_revision_conflict_and_materialization(tmp_path):
    source = tmp_path / "inert-image-contract.png"
    original = b"opaque fixture for Core hashing only; not image or native qualification"
    source.write_bytes(original)
    report = {"checks": [], "effectcraft_phases": [{"core_instance_id": None}]}
    materialized = proof.asset_sync(source, SimpleNamespace(output=tmp_path), report)
    assert source.read_bytes() == materialized.read_bytes() == original
    assert report["asset_sync"]["manifest"]["revision"] == 1
    assert report["asset_sync"]["stale_revision_conflict"]["type"] == "AssetSyncConflictError"
    assert all(row["ok"] for row in report["checks"])
