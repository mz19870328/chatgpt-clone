"""Start de echte server lokaal en praat er MCP mee via het geheime pad."""

import os
import socket
import subprocess
import sys
import time

import anyio
import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

SECRET = "e2e" + "0" * 40


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    port = _free_port()
    env = dict(os.environ, CONNECTOR_SECRET_PATH=SECRET, PORT=str(port),
               GARMINTOKENS=str(tmp_path_factory.mktemp("tokens")),
               GARMIN_EMAIL="moet@genegeerd.worden", GARMIN_PASSWORD="nee")
    env.pop("GARMIN_TOKEN_SECRET", None)
    proc = subprocess.Popen([sys.executable, "-m", "garmin_connector.run"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx.get(f"{base}/healthz").status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.fail(proc.stderr.read().decode())
    yield base
    proc.terminate()
    proc.wait(10)


def test_plain_mcp_path_is_hidden(server):
    assert httpx.post(f"{server}/mcp", json={}).status_code == 404
    assert httpx.get(f"{server}/readyz").status_code == 404


def test_lists_only_read_only_tools_via_secret_path(server):
    from garmin_mcp.tool_annotations import READ_ONLY_TOOLS

    async def run():
        async with streamablehttp_client(f"{server}/{SECRET}/mcp") as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = (await s.list_tools()).tools
                await anyio.sleep(0)
                return tools

    tools = anyio.run(run)
    names = {t.name for t in tools}
    assert len(names) > 50
    assert names <= READ_ONLY_TOOLS
    assert all(t.annotations and t.annotations.readOnlyHint for t in tools)
