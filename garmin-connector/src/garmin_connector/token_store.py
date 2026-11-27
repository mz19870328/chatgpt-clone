"""Garmin-inlogtoken in Google Secret Manager.

Bij het opstarten wordt het token uit Secret Manager naar een tijdelijke map
geschreven (alleen in het geheugen/de container, verdwijnt bij afsluiten).
Garmin ververst het token af en toe; dan schrijft de bibliotheek het nieuwe
token naar die map. Wij zetten dat terug in Secret Manager, zodat de volgende
keer dat de server wakker wordt het verse token gebruikt.

Er wordt GEEN Garmin-data opgeslagen, alleen dit inlogtoken.
"""

import base64
import hashlib
import json
import os
import sys
from pathlib import Path

import requests

METADATA = "http://metadata.google.internal/computeMetadata/v1"
SM_API = "https://secretmanager.googleapis.com/v1"
TOKEN_FILE = "garmin_tokens.json"


def _log(msg: str) -> None:
    print(f"[garmin-connector] {msg}", file=sys.stderr, flush=True)


class SecretManager:
    """Minimale REST-client; gebruikt het service-account van Cloud Run."""

    def __init__(self, secret: str, session: requests.Session | None = None):
        # secret: "projects/<p>/secrets/<naam>" of alleen "<naam>"
        self._http = session or requests.Session()
        if not secret.startswith("projects/"):
            secret = f"projects/{self._project_id()}/secrets/{secret}"
        self.secret = secret

    def _metadata(self, path: str) -> requests.Response:
        r = self._http.get(f"{METADATA}/{path}", headers={"Metadata-Flavor": "Google"}, timeout=5)
        r.raise_for_status()
        return r

    def _project_id(self) -> str:
        return self._metadata("project/project-id").text.strip()

    def _headers(self) -> dict:
        token = self._metadata("instance/service-accounts/default/token").json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def read_latest(self) -> tuple[str, bytes]:
        r = self._http.get(f"{SM_API}/{self.secret}/versions/latest:access", headers=self._headers(), timeout=10)
        r.raise_for_status()
        body = r.json()
        return body["name"], base64.b64decode(body["payload"]["data"])

    def add_version(self, data: bytes) -> str:
        payload = {"payload": {"data": base64.b64encode(data).decode()}}
        r = self._http.post(f"{SM_API}/{self.secret}:addVersion", headers=self._headers(), json=payload, timeout=10)
        r.raise_for_status()
        return r.json()["name"]

    def destroy_version(self, version_name: str) -> None:
        r = self._http.post(f"{SM_API}/{version_name}:destroy", headers=self._headers(), json={}, timeout=10)
        r.raise_for_status()


class TokenSync:
    """Houdt het lokale tokenbestand en Secret Manager gelijk."""

    def __init__(self, store: SecretManager | None, token_dir: Path):
        self.store = store
        self.token_dir = token_dir
        self.path = token_dir / TOKEN_FILE
        self._version: str | None = None
        self._digest: str | None = None

    @staticmethod
    def _hash(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def load(self) -> None:
        self.token_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.token_dir, 0o700)
        if self.store is None:
            _log(f"Geen GARMIN_TOKEN_SECRET: gebruik bestaande tokens in {self.token_dir}")
            if self.path.exists():
                self._digest = self._hash(self.path.read_bytes())
            return
        self._version, data = self.store.read_latest()
        json.loads(data)  # faalt duidelijk als het geheim geen tokenbestand is
        self.path.write_bytes(data)
        os.chmod(self.path, 0o600)
        self._digest = self._hash(data)
        _log(f"Garmin-token geladen uit {self._version}")

    def changed(self) -> bool:
        try:
            return self._hash(self.path.read_bytes()) != self._digest
        except FileNotFoundError:
            return False

    def write_back_if_changed(self) -> bool:
        """Zet een ververst token terug. Geeft True als er iets is weggeschreven."""
        if self.store is None or not self.changed():
            return False
        data = self.path.read_bytes()
        try:
            json.loads(data)
        except ValueError:
            return False  # half geschreven; volgende keer opnieuw
        new_version = self.store.add_version(data)
        old, self._version, self._digest = self._version, new_version, self._hash(data)
        _log(f"Ververst Garmin-token opgeslagen als {new_version}")
        if old:
            try:
                self.store.destroy_version(old)  # houdt het aantal versies (en kosten) laag
            except requests.RequestException as err:
                _log(f"Oude tokenversie {old} niet verwijderd: {err}")
        return True
