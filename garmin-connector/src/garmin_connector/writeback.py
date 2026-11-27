"""ASGI-wrapper: zet een ververst Garmin-token terug vóór het antwoord eindigt.

Cloud Run geeft na het antwoord vrijwel geen rekentijd meer, dus het
terugschrijven gebeurt net voordat het laatste stuk van het antwoord vertrekt.
"""

import anyio

from .token_store import TokenSync, _log


class TokenWriteBack:
    def __init__(self, app, sync: TokenSync):
        self._app = app
        self._sync = sync

    async def _flush(self) -> None:
        try:
            await anyio.to_thread.run_sync(self._sync.write_back_if_changed)
        except Exception as err:  # nooit een antwoord laten mislukken hierdoor
            _log(f"Token terugschrijven mislukt: {err}")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def send_wrapper(message):
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                await self._flush()
            await send(message)

        await self._app(scope, receive, send_wrapper)
