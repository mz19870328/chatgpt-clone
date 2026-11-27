from garmin_mcp.tool_annotations import ADDITIVE_TOOLS, DESTRUCTIVE_TOOLS, READ_ONLY_TOOLS

from garmin_connector.run import configure_environment
from garmin_connector.tools import allowed_tools


def test_default_profile_is_read_only():
    tools = set(allowed_tools(None))
    assert tools and tools <= READ_ONLY_TOOLS
    assert not tools & (ADDITIVE_TOOLS | DESTRUCTIVE_TOOLS)
    for expected in ("get_activities", "get_sleep_data", "get_hrv_data", "get_training_status"):
        assert expected in tools


def test_all_profile_still_read_only():
    tools = set(allowed_tools("all"))
    assert tools == set(READ_ONLY_TOOLS)
    assert "delete_activity" not in tools and "set_activity_name" not in tools


def test_configure_environment_strips_credentials_and_forces_http():
    env = {"GARMIN_EMAIL": "x", "GARMIN_PASSWORD": "y", "GARMIN_TOOL_PROFILE": "minimal",
           "GARMIN_DISABLED_TOOLS": "get_activities", "PORT": "9999"}
    tools = configure_environment(env)
    assert "GARMIN_EMAIL" not in env and "GARMIN_PASSWORD" not in env
    assert "GARMIN_TOOL_PROFILE" not in env
    assert env["GARMIN_ENABLED_TOOLS"].split(",") == tools
    assert env["GARMIN_MCP_TRANSPORT"] == "streamable-http"
    assert env["GARMIN_MCP_STATELESS_HTTP"] == "true"
    assert env["GARMIN_MCP_PORT"] == "9999"
