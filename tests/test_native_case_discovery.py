import pytest

from scripts.native_acceptance import initialize, select_tool_name


@pytest.mark.parametrize("name", ["native_call", "effectcraft_core__native_call"])
def test_live_tool_selection_uses_one_advertised_name(name):
    assert select_tool_name(["load_skill", name], "native_call") == name


@pytest.mark.parametrize(
    "names", [[], ["other"], ["native_call", "effectcraft_core__native_call"], ["native_call", "native_call"]]
)
def test_live_tool_selection_refuses_missing_or_ambiguous_name(names):
    with pytest.raises(ValueError, match="one typed"):
        select_tool_name(names, "native_call")


def test_local_tool_name_does_not_match_an_unseparated_suffix():
    with pytest.raises(ValueError):
        select_tool_name(["some_native_call"], "native_call")


@pytest.mark.parametrize("loaded", [True, False])
def test_discovery_retains_responses_before_validation_or_later_failure(loaded):
    class Client:
        def request(self, method, *args, **kwargs):
            return {"serverInfo": {"name": "dcc-mcp-effectcraft"}} if method == "initialize" else None

        def call(self, *args):
            return {"loaded": loaded, "details": "fixture response"}

        def tools(self):
            raise RuntimeError("fixture tools/list failure")

    report = {"checks": []}
    with pytest.raises((ValueError, RuntimeError)):
        initialize(Client(), "effectcraft", report)
    discovery = report["core_discovery"][0]
    assert discovery["initialize"]["serverInfo"]["name"] == "dcc-mcp-effectcraft"
    assert discovery["load_skill"] == {"loaded": loaded, "details": "fixture response"}
    assert "tools_list" not in discovery
