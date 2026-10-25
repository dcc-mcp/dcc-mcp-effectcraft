from dcc_mcp_core.skill import skill_entry

from dcc_mcp_effectcraft.server import dispatch


@skill_entry
def main(**params):
    return dispatch("native_describe", **params)
