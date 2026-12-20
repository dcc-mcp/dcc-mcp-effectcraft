import json
import socket
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest
from mcp import StdioServerParameters

from dcc_mcp_effectcraft import EffectCraftMcpServer
from dcc_mcp_effectcraft import server as module
from dcc_mcp_effectcraft.sdk import ManagedMcpSession
from scripts.native_acceptance import select_tool_name


class CoreClient:
    def __init__(self, url):
        self.url, self.session, self.counter = url, None, 0

    def rpc(self, method, params):
        self.counter += 1
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        request = urllib.request.Request(
            self.url,
            headers=headers,
            data=json.dumps({"jsonrpc": "2.0", "id": self.counter, "method": method, "params": params}).encode(),
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            self.session = response.headers.get("Mcp-Session-Id", self.session)
            value = json.load(response)
        assert "error" not in value, value
        return value["result"]

    def call(self, name, arguments=None):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments or {}})
        assert not result.get("isError"), result
        return result.get("structuredContent") or json.loads(result["content"][0]["text"])

    def tools(self):
        tools, cursor, seen = [], None, set()
        for _ in range(32):
            page = self.rpc("tools/list", {"cursor": cursor} if cursor else {})
            tools.extend(page["tools"])
            assert len(tools) <= 1024
            cursor = page.get("nextCursor")
            if not cursor:
                return tools
            assert cursor not in seen
            seen.add(cursor)
        raise AssertionError("tool pagination exceeds32pages")


def test_effectcraft_real_core_http_skill_routing_owned_stdio_and_shutdown(monkeypatch, tmp_path):
    fake = Path(__file__).parent / "effectcraft_fake_peer.py"
    monkeypatch.setattr(
        ManagedMcpSession,
        "_parameters",
        lambda self: StdioServerParameters(command=sys.executable, args=[str(fake)], cwd=str(self.config.cwd)),
    )
    captured = []
    original = module.DccServerOptions.from_env

    def options(*args, **kwargs):
        configured = original(*args, **kwargs)
        captured.append(configured)
        return configured

    monkeypatch.setattr(module.DccServerOptions, "from_env", options)
    instance = EffectCraftMcpServer(cli=sys.executable, workspace=tmp_path, registry_dir=str(tmp_path / "registry"))
    try:
        handle = instance.start(install_atexit_hook=False)
        assert instance.native.state == "ready"
        assert captured[0].instance_type == "standalone" and captured[0].diagnostics.dcc_pid is None
        assert captured[0].gateway.remote_port == captured[0].gateway.port == 0
        assert captured[0].gateway.remote_host == "127.0.0.1"
        client = CoreClient(handle.mcp_url())
        initialized = client.rpc(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "effectcraft-core-test", "version": "1"},
            },
        )
        assert initialized["serverInfo"]["name"] == "dcc-mcp-effectcraft"
        initial_tools = client.tools()
        loaded = client.call(
            select_tool_name([tool["name"] for tool in initial_tools], "load_skill"), {"skill_name": "effectcraft-core"}
        )
        assert loaded["loaded"] and loaded["tool_count"] == 3
        live_tools = client.tools()
        names = [tool["name"] for tool in live_tools]
        selected = {name: select_tool_name(names, name) for name in ("native_tools", "native_describe", "native_call")}
        call_contract = next(tool for tool in live_tools if tool["name"] == selected["native_call"])
        assert call_contract["inputSchema"]["required"] == ["name"]
        assert call_contract["inputSchema"]["properties"]["name"]["type"] == "string"
        assert call_contract["inputSchema"]["additionalProperties"] is False
        hints = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
        assert {key: call_contract["annotations"][key] for key in hints} == {
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        }
        for bare in ("native_tools", "native_describe"):
            contract = next(tool for tool in live_tools if tool["name"] == selected[bare])
            assert {key: contract["annotations"][key] for key in hints} == {
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            }
        assert client.call(selected["native_tools"])["server_info"]["name"] == "effectcraft"
        described = client.call(selected["native_describe"], {"name": "get_project"})
        assert described["inputSchema"]["type"] == "object"
        first = client.call(selected["native_call"], {"name": "get_project"})
        second = client.call(selected["native_call"], {"name": "get_project"})
        assert json.loads(first["native"]["content"][0]["text"])["calls"] == 1
        assert json.loads(second["native"]["content"][0]["text"])["calls"] == 2
        rejected = client.rpc(
            "tools/call",
            {
                "name": selected["native_call"],
                "arguments": {"name": "run_script", "arguments": {"code": "unreviewed"}},
            },
        )
        assert rejected.get("isError")
    finally:
        instance.stop()
    assert instance.native.state == "closed" and not instance.native.client._thread.is_alive()
    with socket.socket() as probe:
        probe.settimeout(1)
        assert probe.connect_ex(("127.0.0.1", handle.port)) != 0


def test_effectcraft_does_not_advertise_ready_from_path_hint(monkeypatch, tmp_path):
    def fail(self):
        raise RuntimeError("native handshake refused")

    monkeypatch.setattr(module.EffectCraftNativeSession, "list_tools", fail)
    instance = EffectCraftMcpServer(cli=sys.executable, workspace=tmp_path, registry_dir=str(tmp_path / "registry"))
    with pytest.raises(RuntimeError, match="handshake refused"):
        instance.start(install_atexit_hook=False)
    assert instance._handle is None and instance.native.state == "closed"


@pytest.mark.parametrize("action", ["native_tools", "native_describe"])
def test_discovery_failure_refreshes_published_readiness(action):
    native = SimpleNamespace(state="ready")
    readiness = []

    def fail(*args):
        native.state = "indeterminate"
        raise RuntimeError("fixture peer EOF")

    native.list_tools = native.describe_tool = fail
    instance = SimpleNamespace(
        native=native, _readiness=SimpleNamespace(refresh_dcc_ready=lambda: readiness.append(native.state == "ready"))
    )
    token = module.active_server.set(instance)
    try:
        with pytest.raises(RuntimeError, match="EOF"):
            module.dispatch(action, name="get_project")
    finally:
        module.active_server.reset(token)
    assert readiness == [False]


def test_start_failure_keeps_primary_error_over_teardown_error(monkeypatch, tmp_path, caplog):
    primary = RuntimeError("primary start failure")
    cleanup = RuntimeError("secondary teardown failure")

    def fail_tools(self):
        raise primary

    def fail_close(self):
        raise cleanup

    monkeypatch.setattr(module.EffectCraftNativeSession, "list_tools", fail_tools)
    monkeypatch.setattr(module.EffectCraftNativeSession, "close", fail_close)
    instance = EffectCraftMcpServer(cli=sys.executable, workspace=tmp_path, registry_dir=str(tmp_path / "registry"))
    with pytest.raises(RuntimeError, match="primary start failure") as caught:
        instance.start(install_atexit_hook=False)
    assert caught.value is primary
    assert instance.cleanup_errors == [cleanup]
    assert "teardown failed after lifecycle error" in caplog.text


def test_init_failure_keeps_primary_error_over_teardown_error(monkeypatch, tmp_path, caplog):
    primary = RuntimeError("primary init failure")
    cleanup = RuntimeError("secondary teardown failure")

    def fail_register(self, **kwargs):
        raise primary

    def fail_close(self):
        raise cleanup

    monkeypatch.setattr(EffectCraftMcpServer, "register_builtin_actions", fail_register)
    monkeypatch.setattr(module.EffectCraftNativeSession, "close", fail_close)
    with pytest.raises(RuntimeError, match="primary init failure") as caught:
        EffectCraftMcpServer(cli=sys.executable, workspace=tmp_path, registry_dir=str(tmp_path / "registry"))
    assert caught.value is primary
    assert "teardown failed after lifecycle error" in caplog.text


@pytest.mark.parametrize("stop_fails", [True, False])
def test_stop_preserves_primary_or_surfaces_standalone_teardown_error(monkeypatch, tmp_path, caplog, stop_fails):
    primary = RuntimeError("primary stop failure")
    cleanup = RuntimeError("secondary teardown failure")

    def super_stop(self, **kwargs):
        if stop_fails:
            raise primary
        return "stopped"

    def fail_close(self):
        raise cleanup

    monkeypatch.setattr(module.DccServerBase, "stop", super_stop)
    monkeypatch.setattr(module.EffectCraftNativeSession, "close", fail_close)
    instance = EffectCraftMcpServer(cli=sys.executable, workspace=tmp_path, registry_dir=str(tmp_path / "registry"))
    with pytest.raises(RuntimeError) as caught:
        instance.stop()
    if stop_fails:
        assert caught.value is primary
        assert instance.cleanup_errors == [cleanup]
        assert "teardown failed after lifecycle error" in caplog.text
    else:
        assert caught.value is cleanup
        assert instance.cleanup_errors == []
