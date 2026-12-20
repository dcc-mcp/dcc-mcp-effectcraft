import json
from types import SimpleNamespace

import pytest

from scripts import native_acceptance as proof


@pytest.mark.parametrize("mode", ["clean", "mismatch", "tracked_dirty", "untracked_source"])
def test_adapter_source_identity_and_cleanliness(monkeypatch, mode):
    expected = "a" * 40
    repo_root = str(proof.Path(proof.__file__).resolve().parents[1])

    def checkout(command, **kwargs):
        if command == ["git", "-C", repo_root, "rev-parse", "HEAD"]:
            return ("b" * 40 if mode == "mismatch" else expected) + "\n"
        if command == ["git", "-C", repo_root, "status", "--porcelain", "--untracked-files=no"]:
            return " M src/dcc_mcp_effectcraft/server.py\n" if mode == "tracked_dirty" else ""
        if command == [
            "git",
            "-C",
            repo_root,
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            "src",
            "scripts",
        ]:
            return "?? src/dcc_mcp_effectcraft/extra.py\n" if mode == "untracked_source" else ""
        raise AssertionError(f"unexpected git command: {command}")

    monkeypatch.setattr(proof.subprocess, "check_output", checkout)
    if mode == "clean":
        assert proof.validate_adapter_source(expected) == expected
    elif mode == "mismatch":
        with pytest.raises(ValueError, match="differs from tested checkout"):
            proof.validate_adapter_source(expected)
    elif mode == "tracked_dirty":
        with pytest.raises(ValueError, match="modified tracked files"):
            proof.validate_adapter_source(expected)
    else:
        with pytest.raises(ValueError, match="untracked source or script files"):
            proof.validate_adapter_source(expected)


def test_adapter_source_cleanliness_allows_ci_companion_dirs(monkeypatch, tmp_path):
    import subprocess

    repo = tmp_path / "adapter"
    (repo / "src").mkdir(parents=True)
    (repo / "scripts").mkdir()
    script = repo / "scripts" / "native_acceptance.py"
    script.write_text("# fixture\n", encoding="utf-8")
    (repo / "src" / "mod.py").write_text("# fixture\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Fixture"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "fixture@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "fixture"], check=True)
    head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    (repo / "pdfcraft-proof").mkdir()
    (repo / "pdfcraft-proof" / "README.md").write_text("companion checkout\n", encoding="utf-8")
    (repo / "runtime").mkdir()
    (repo / "runtime" / "cli").write_text("runtime\n", encoding="utf-8")
    monkeypatch.setattr(proof, "__file__", str(script))
    assert proof.validate_adapter_source(head) == head
    (repo / "src" / "stray.py").write_text("stray\n", encoding="utf-8")
    with pytest.raises(ValueError, match="untracked source or script files"):
        proof.validate_adapter_source(head)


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
