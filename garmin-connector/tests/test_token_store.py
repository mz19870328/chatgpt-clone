import asyncio
import json

from garmin_connector.token_store import TokenSync
from garmin_connector.writeback import TokenWriteBack


class FakeStore:
    def __init__(self, data):
        self.versions = {"v1": data}
        self.latest = "v1"
        self.destroyed = []

    def read_latest(self):
        return self.latest, self.versions[self.latest]

    def add_version(self, data):
        name = f"v{len(self.versions) + 1}"
        self.versions[name] = data
        self.latest = name
        return name

    def destroy_version(self, name):
        self.destroyed.append(name)


TOKEN = json.dumps({"di_token": "abc", "di_refresh_token": "r1"}).encode()


def test_load_writes_private_file(tmp_path):
    store = FakeStore(TOKEN)
    sync = TokenSync(store, tmp_path / "t")
    sync.load()
    assert sync.path.read_bytes() == TOKEN
    assert oct(sync.path.stat().st_mode & 0o777) == "0o600"
    assert not sync.write_back_if_changed()  # niets veranderd -> niets schrijven


def test_refreshed_token_is_written_back_and_old_destroyed(tmp_path):
    store = FakeStore(TOKEN)
    sync = TokenSync(store, tmp_path / "t")
    sync.load()
    new = json.dumps({"di_token": "def", "di_refresh_token": "r2"}).encode()
    sync.path.write_bytes(new)
    assert sync.write_back_if_changed()
    assert store.versions[store.latest] == new and store.destroyed == ["v1"]
    assert not sync.write_back_if_changed()


def test_half_written_file_is_ignored(tmp_path):
    store = FakeStore(TOKEN)
    sync = TokenSync(store, tmp_path / "t")
    sync.load()
    sync.path.write_bytes(b'{"di_tok')
    assert not sync.write_back_if_changed()
    assert store.latest == "v1"


def test_writeback_happens_before_final_body(tmp_path):
    store = FakeStore(TOKEN)
    sync = TokenSync(store, tmp_path / "t")
    sync.load()
    order = []

    async def app(scope, receive, send):
        sync.path.write_bytes(json.dumps({"di_token": "new"}).encode())  # refresh tijdens tool-call
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"x", "more_body": True})
        await send({"type": "http.response.body", "body": b"y"})

    async def send(message):
        order.append((message["type"], store.latest))

    asyncio.run(TokenWriteBack(app, sync)({"type": "http"}, None, send))
    assert order[-1] == ("http.response.body", "v2")  # al opgeslagen vóór het laatste stuk
    assert order[1] == ("http.response.body", "v1")
