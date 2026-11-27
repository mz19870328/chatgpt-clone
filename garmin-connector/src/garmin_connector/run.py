"""Startpunt voor Cloud Run.

1. Haalt het Garmin-token uit Secret Manager (of gebruikt een lokale map).
2. Laat alleen alleen-lezen tools toe.
3. Start de upstream garmin-mcp server over HTTP, zonder sessies (stateless),
   alleen bereikbaar via https://<service>/<CONNECTOR_SECRET_PATH>/mcp.

Omgevingsvariabelen:
  CONNECTOR_SECRET_PATH  verplicht, >= 32 tekens
  GARMIN_TOKEN_SECRET    naam van het geheim in Secret Manager (leeg = lokaal)
  GARMIN_TOOL_PROFILE    standaard "health,training,activities"
  PORT                   gezet door Cloud Run (standaard 8080)
"""

import os
import sys
from pathlib import Path

from .gate import validate_secret, SecretPathGate
from .token_store import SecretManager, TokenSync, _log
from .tools import allowed_tools
from .writeback import TokenWriteBack

LOCAL_TOKEN_DIR = Path("/tmp/garmin-tokens")


def configure_environment(env: dict) -> list[str]:
    """Zet de upstream-instellingen. Geeft de toegestane tools terug."""
    tools = allowed_tools(env.get("GARMIN_TOOL_PROFILE"))
    # Een expliciete allowlist zonder profiel: alleen deze tools bestaan.
    env.pop("GARMIN_TOOL_PROFILE", None)
    env.pop("GARMIN_DISABLED_TOOLS", None)
    env["GARMIN_ENABLED_TOOLS"] = ",".join(tools)
    env["GARMIN_MCP_TRANSPORT"] = "streamable-http"
    env["GARMIN_MCP_STATELESS_HTTP"] = "true"
    env["GARMIN_MCP_HOST"] = "0.0.0.0"
    env["GARMIN_MCP_PORT"] = env.get("PORT", "8080")
    # Nooit met wachtwoord inloggen op de server: alleen met het token.
    for key in ("GARMIN_EMAIL", "GARMIN_PASSWORD", "GARMIN_EMAIL_FILE",
                "GARMIN_PASSWORD_FILE", "GARMIN_MCP_HTTP_TOKEN"):
        env.pop(key, None)
    return tools


def wrap_http_app(secret: str, sync: TokenSync) -> None:
    """Laat FastMCP's HTTP-app altijd door onze poort en token-sync lopen."""
    from mcp.server.fastmcp import FastMCP

    original = FastMCP.streamable_http_app

    def build(self, *args, **kwargs):
        return SecretPathGate(TokenWriteBack(original(self, *args, **kwargs), sync), secret)

    FastMCP.streamable_http_app = build


def main() -> None:
    try:
        secret = validate_secret(os.environ.get("CONNECTOR_SECRET_PATH", ""))
        tools = configure_environment(os.environ)
    except ValueError as err:
        print(str(err), file=sys.stderr)
        sys.exit(1)

    secret_name = os.environ.get("GARMIN_TOKEN_SECRET", "").strip()
    if secret_name:
        token_dir = LOCAL_TOKEN_DIR
        sync = TokenSync(SecretManager(secret_name), token_dir)
    else:
        token_dir = Path(os.environ.get("GARMINTOKENS", "~/.garminconnect")).expanduser()
        sync = TokenSync(None, token_dir)
    try:
        sync.load()
    except Exception as err:
        print(f"Garmin-token laden mislukt: {err}", file=sys.stderr)
        sys.exit(1)
    os.environ["GARMINTOKENS"] = str(token_dir)

    wrap_http_app(secret, sync)
    _log(f"Alleen-lezen: {len(tools)} tools. Endpoint: /<CONNECTOR_SECRET_PATH>/mcp")

    import garmin_mcp
    garmin_mcp.main()


if __name__ == "__main__":
    main()
