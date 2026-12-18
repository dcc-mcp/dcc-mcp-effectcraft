import io
import json
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from scripts import effectcraft_case_client as client_module
from scripts.effectcraft_case_client import McpClient
from scripts.native_acceptance import exception_receipt


class Response:
    def __init__(self, data):
        self.data, self.headers = data, {"Mcp-Session-Id": "fixture-session"}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, size):
        assert size == 4 * 1024 * 1024 + 1
        return self.data


def test_http_case_selects_exact_response_id_from_sse_without_retry(monkeypatch):
    calls = []

    def open_(request, **kwargs):
        calls.append(request)
        assert kwargs["timeout"] == 180
        body = {"id": 1, "result": {"native": "fixture"}}
        return Response(('data: {"method":"notification"}\n\ndata: ' + json.dumps(body) + "\n\n").encode())

    monkeypatch.setattr(client_module.urllib.request, "urlopen", open_)
    client = McpClient("http://127.0.0.1/fixture-never-contacted")
    assert client.request("tools/list", {}) == {"native": "fixture"}
    assert client.session_id == "fixture-session"
    assert len(calls) == 1


@pytest.mark.parametrize("body", [b'{"id":2,"result":{}}', b'data: {"id":1,"result":{}}\ndata: {"id":1,"result":{}}\n'])
def test_http_case_rejects_unmatched_or_duplicate_response_ids(monkeypatch, body):
    monkeypatch.setattr(client_module.urllib.request, "urlopen", lambda *a, **k: Response(body))
    with pytest.raises((RuntimeError, ValueError)):
        McpClient("http://127.0.0.1/fixture-never-contacted").request("tools/list", {})


def test_http_case_tool_catalog_refuses_repeated_cursor(monkeypatch):
    client = McpClient("fixture://not-network")
    monkeypatch.setattr(client, "request", lambda *_: {"tools": [], "nextCursor": "same"})
    with pytest.raises(RuntimeError, match="repeated"):
        client.tools()


def test_http_case_tool_catalog_is_bounded(monkeypatch):
    client = McpClient("fixture://not-network")
    monkeypatch.setattr(client, "request", lambda *_: {"tools": [SimpleNamespace()] * 1025})
    with pytest.raises(RuntimeError, match="1024"):
        client.tools()


@pytest.mark.parametrize("mode", ["json", "empty", "oversized", "read_failure"])
def test_http_error_retains_bounded_body_status_and_read_failure_without_retry(monkeypatch, mode):
    body = {"json": b'{"error":"fixture refusal"}', "empty": b"", "oversized": b"x" * (4 * 1024 * 1024 + 2)}
    stream = io.BytesIO(body.get(mode, b""))
    error = HTTPError("http://fixture.invalid", 503, "fixture unavailable", {}, stream)
    calls = []

    def read_failure(_):
        raise OSError("fixture read failed")

    if mode == "read_failure":
        monkeypatch.setattr(error, "read", read_failure)

    def open_(*args, **kwargs):
        calls.append(True)
        raise error

    monkeypatch.setattr(client_module.urllib.request, "urlopen", open_)
    with pytest.raises(HTTPError) as caught:
        McpClient("http://fixture.invalid").request("tools/call", {})
    receipt = exception_receipt(caught.value)["http_response"]
    assert receipt["status"] == 503 and calls == [True]
    if mode == "read_failure":
        assert receipt["read_error"]["message"] == "fixture read failed"
    else:
        assert bytes.fromhex(receipt["body_hex"]) == body[mode][: 4 * 1024 * 1024]
        assert receipt["truncated"] is (mode == "oversized")
    assert stream.closed
