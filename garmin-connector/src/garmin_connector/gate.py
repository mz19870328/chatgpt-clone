"""ASGI-poort: de MCP-server is alleen bereikbaar via een geheim pad.

https://<service>/<geheim>/mcp  ->  intern /mcp
Elk ander pad krijgt 404, zodat zonder het geheim niet eens zichtbaar is dat
hier een MCP-server draait. Alleen /healthz blijft open (verraadt niets).
"""

import hmac

from starlette.responses import PlainTextResponse

OPEN_PATHS = frozenset({"/healthz"})
MIN_SECRET_LENGTH = 32


def validate_secret(secret: str) -> str:
    secret = (secret or "").strip().strip("/")
    if len(secret) < MIN_SECRET_LENGTH or not secret.replace("-", "").replace("_", "").isalnum():
        raise ValueError(
            f"CONNECTOR_SECRET_PATH moet minstens {MIN_SECRET_LENGTH} tekens zijn "
            "(alleen letters, cijfers, - en _). Maak er een met: openssl rand -hex 24"
        )
    return secret


class SecretPathGate:
    def __init__(self, app, secret: str, inner_path: str = "/mcp"):
        self._app = app
        self._secret = validate_secret(secret).encode()
        self._inner = inner_path

    def _rewrite(self, path: str) -> str | None:
        """Geeft het interne pad terug als het geheim klopt, anders None."""
        if path in OPEN_PATHS:
            return path
        parts = path.split("/", 2)  # ['', geheim, rest]
        if len(parts) < 3:
            return None
        if not hmac.compare_digest(parts[1].encode(), self._secret):
            return None
        rest = "/" + parts[2]
        if rest.rstrip("/") == self._inner:
            return self._inner
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            # lifespan e.d. ongewijzigd door: de MCP-sessiemanager heeft die nodig
            await self._app(scope, receive, send)
            return
        inner = self._rewrite(scope.get("path", ""))
        if inner is None:
            await PlainTextResponse("Not Found", status_code=404)(scope, receive, send)
            return
        scope = dict(scope, path=inner, raw_path=inner.encode())
        await self._app(scope, receive, send)
