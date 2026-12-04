"""Local JSON store, Firestore store (against an in-memory fake) and resilient fallback."""

from __future__ import annotations

from typing import Any

import pytest

from backend.crm_store import FirestoreStore, LocalJsonStore, ResilientStore, build_store


class _Snap:
    def __init__(self, doc_id: str, data: dict[str, Any] | None, coll: _Coll) -> None:
        self.id, self._data, self.exists = doc_id, data, data is not None
        self.reference = _Doc(coll, doc_id)

    def to_dict(self) -> dict[str, Any]:
        return dict(self._data or {})


class _Doc:
    def __init__(self, coll: _Coll, doc_id: str) -> None:
        self.coll, self.id = coll, doc_id

    async def get(self) -> _Snap:
        return _Snap(self.id, self.coll.rows.get(self.id), self.coll)

    async def set(self, data: dict[str, Any]) -> None:
        self.coll.rows[self.id] = data

    async def delete(self) -> None:
        self.coll.rows.pop(self.id, None)


class _Coll:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self._limit: int | None = None

    def document(self, doc_id: str) -> _Doc:
        return _Doc(self, doc_id)

    def limit(self, n: int) -> _Coll:
        self._limit = n
        return self

    async def stream(self):  # type: ignore[no-untyped-def]
        items = list(self.rows.items())[: self._limit or None]
        self._limit = None
        for doc_id, data in items:
            yield _Snap(doc_id, data, self)


class FakeFirestore:
    def __init__(self) -> None:
        self.colls: dict[str, _Coll] = {}

    def collection(self, name: str) -> _Coll:
        return self.colls.setdefault(name, _Coll())


async def test_local_store_roundtrip() -> None:
    store = LocalJsonStore()
    assert await store.ping()
    assert (await store.get_client("gurpreet"))["client_id"] == "C001"
    assert await store.get_client("nobody") is None
    assert len(await store.list_meetings()) == 40
    mid = await store.add_meeting({"goal": "x"})
    tid = await store.add_task({"type": "follow_up"})
    assert mid.startswith("L") and tid
    await store.put_idempotent("k", {"ok": 1})
    assert await store.get_idempotent("k") == {"ok": 1}
    await store.reset()
    assert len(await store.list_meetings()) == 40
    assert await store.list_tasks() == []
    assert await store.get_idempotent("k") is None


async def test_firestore_store_with_fake() -> None:
    db = FakeFirestore()
    store = FirestoreStore(db)
    assert not await store.ping()
    local = LocalJsonStore()
    for c in await local.list_clients():
        await db.collection("clients").document(c["client_id"]).set(c)
    assert await store.ping()
    assert (await store.get_client("C001"))["city"] == "Ludhiana"
    assert (await store.get_client("Gurpreet"))["client_id"] == "C001"
    assert await store.get_client("zzz") is None
    mid = await store.add_meeting({"goal": "edu"})
    await store.add_task({"type": "follow_up"})
    assert len(await store.list_meetings()) == 1 and len(await store.list_tasks()) == 1
    await store.put_idempotent("k", {"status": "synced"})
    assert await store.get_idempotent("k") == {"status": "synced"}
    assert await store.get_idempotent("missing") is None
    await store.reset()
    assert await store.list_tasks() == [] and mid.startswith("L")
    assert await store.list_meetings() == []


async def test_resilient_store_falls_back() -> None:
    class Down:
        backend_name = "firestore"

        async def get_client(self, key: str) -> None:
            raise ConnectionError("unavailable")

        async def ping(self) -> bool:
            return True

    store = ResilientStore(Down(), LocalJsonStore())
    assert store.backend_name == "firestore"
    assert await store.ping()
    assert (await store.get_client("C001"))["client_id"] == "C001"
    assert store.degraded and store.backend_name == "firestore+fallback"


def test_build_store_local(settings, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    assert isinstance(build_store(settings), LocalJsonStore)
    from tests.conftest import make_settings

    s = make_settings(monkeypatch, USE_LOCAL_STORE="0", GOOGLE_CLOUD_PROJECT="demo-project")
    store = build_store(s)
    assert isinstance(store, ResilientStore | LocalJsonStore)
