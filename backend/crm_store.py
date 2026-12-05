"""CRM store: Firestore in production, local JSON fallback offline.

The local store keeps runtime writes in memory only, so the container can run
with a read-only filesystem and no raw data is ever written to disk.
"""

from __future__ import annotations

import asyncio
import copy
import json
import random
import time
import uuid
from typing import Any, Protocol

from backend.config import DATA_DIR, Settings
from backend.observability import METRICS, get_logger

log = get_logger("crm_store")
IDEMPOTENCY_TTL_S = 86_400.0
WRITE_OPS = frozenset({"add_meeting", "add_task", "put_idempotent", "kv_put"})


class CrmStore(Protocol):
    """Minimal async CRM interface used by tools, webhook and insights."""

    backend_name: str

    async def ping(self) -> bool: ...
    async def get_client(self, key: str) -> dict[str, Any] | None: ...
    async def list_clients(self) -> list[dict[str, Any]]: ...
    async def list_meetings(self) -> list[dict[str, Any]]: ...
    async def add_meeting(self, record: dict[str, Any]) -> str: ...
    async def add_task(self, task: dict[str, Any]) -> str: ...
    async def list_tasks(self) -> list[dict[str, Any]]: ...
    async def get_idempotent(self, key: str, ttl_s: float = ...) -> dict[str, Any] | None: ...
    async def put_idempotent(self, key: str, response: dict[str, Any]) -> None: ...
    async def kv_get(self, collection: str, key: str) -> dict[str, Any] | None: ...
    async def kv_put(self, collection: str, key: str, value: dict[str, Any]) -> None: ...
    async def reset(self) -> None: ...


def _match(client: dict[str, Any], key: str) -> bool:
    needle = key.strip().lower()
    if not needle:
        return False
    return needle in {
        str(client.get("client_id", "")).lower(),
        str(client.get("name", "")).lower(),
        str(client.get("display_name", "")).lower(),
    } or str(client.get("name", "")).lower().startswith(needle)


class LocalJsonStore:
    """Seeded from data/*.json; runtime writes live in memory."""

    backend_name = "local_json"

    def __init__(self) -> None:
        self._seed_clients = json.loads((DATA_DIR / "clients.json").read_text())
        self._seed_meetings = json.loads((DATA_DIR / "meetings.json").read_text())
        self._meetings: list[dict[str, Any]] = []
        self._tasks: list[dict[str, Any]] = []
        self._idem: dict[str, tuple[float, dict[str, Any]]] = {}
        self._kv: dict[tuple[str, str], dict[str, Any]] = {}

    async def ping(self) -> bool:
        return bool(self._seed_clients)

    async def get_client(self, key: str) -> dict[str, Any] | None:
        for client in self._seed_clients:
            if _match(client, key):
                return copy.deepcopy(client)
        return None

    async def list_clients(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._seed_clients)

    async def list_meetings(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._seed_meetings + self._meetings)

    async def add_meeting(self, record: dict[str, Any]) -> str:
        record = {**record, "meeting_id": record.get("meeting_id") or f"L{uuid.uuid4().hex[:8]}"}
        record.setdefault("synced_at", time.time())
        self._meetings.append(record)
        return str(record["meeting_id"])

    async def add_task(self, task: dict[str, Any]) -> str:
        task = {**task, "task_id": task.get("task_id") or f"T{uuid.uuid4().hex[:8]}"}
        self._tasks.append(task)
        return str(task["task_id"])

    async def list_tasks(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._tasks)

    async def get_idempotent(
        self, key: str, ttl_s: float = IDEMPOTENCY_TTL_S
    ) -> dict[str, Any] | None:
        hit = self._idem.get(key)
        if hit is None or time.time() - hit[0] > ttl_s:
            return None
        return copy.deepcopy(hit[1])

    async def put_idempotent(self, key: str, response: dict[str, Any]) -> None:
        self._idem[key] = (time.time(), copy.deepcopy(response))

    async def kv_get(self, collection: str, key: str) -> dict[str, Any] | None:
        return copy.deepcopy(self._kv.get((collection, key)))

    async def kv_put(self, collection: str, key: str, value: dict[str, Any]) -> None:
        self._kv[(collection, key)] = copy.deepcopy(value)

    async def reset(self) -> None:
        self._meetings.clear()
        self._tasks.clear()
        self._idem.clear()
        self._kv.clear()


class FirestoreStore:
    """Firestore-backed store (collections: clients, meetings, tasks, idempotency)."""

    backend_name = "firestore"

    def __init__(self, client: Any) -> None:
        self._db = client

    async def ping(self) -> bool:
        async for _ in self._db.collection("clients").limit(1).stream():
            return True
        return False

    async def get_client(self, key: str) -> dict[str, Any] | None:
        snap = await self._db.collection("clients").document(key.strip()).get()
        if snap.exists:
            return snap.to_dict()
        for client in await self.list_clients():
            if _match(client, key):
                return client
        return None

    async def _all(self, name: str) -> list[dict[str, Any]]:
        return [doc.to_dict() async for doc in self._db.collection(name).stream()]

    async def list_clients(self) -> list[dict[str, Any]]:
        return await self._all("clients")

    async def list_meetings(self) -> list[dict[str, Any]]:
        return await self._all("meetings")

    async def add_meeting(self, record: dict[str, Any]) -> str:
        meeting_id = record.get("meeting_id") or f"L{uuid.uuid4().hex[:8]}"
        await (
            self._db.collection("meetings")
            .document(meeting_id)
            .set({**record, "meeting_id": meeting_id, "synced_at": time.time()})
        )
        return str(meeting_id)

    async def add_task(self, task: dict[str, Any]) -> str:
        task_id = task.get("task_id") or f"T{uuid.uuid4().hex[:8]}"
        await self._db.collection("tasks").document(task_id).set({**task, "task_id": task_id})
        return str(task_id)

    async def list_tasks(self) -> list[dict[str, Any]]:
        return await self._all("tasks")

    async def get_idempotent(
        self, key: str, ttl_s: float = IDEMPOTENCY_TTL_S
    ) -> dict[str, Any] | None:
        snap = await self._db.collection("idempotency").document(key).get()
        if not snap.exists:
            return None
        data = snap.to_dict()
        if time.time() - float(data.get("created", 0)) > ttl_s:
            return None
        return data.get("response")

    async def put_idempotent(self, key: str, response: dict[str, Any]) -> None:
        await (
            self._db.collection("idempotency")
            .document(key)
            .set({"response": response, "created": time.time()})
        )

    async def kv_get(self, collection: str, key: str) -> dict[str, Any] | None:
        snap = await self._db.collection(collection).document(key).get()
        return snap.to_dict() if snap.exists else None

    async def kv_put(self, collection: str, key: str, value: dict[str, Any]) -> None:
        await self._db.collection(collection).document(key).set(value)

    async def reset(self) -> None:
        for name in ("tasks", "idempotency", "live_sessions"):
            async for doc in self._db.collection(name).stream():
                await doc.reference.delete()
        async for doc in self._db.collection("meetings").stream():
            if str(doc.id).startswith("L"):
                await doc.reference.delete()


class ResilientStore:
    """Primary store with bounded, jittered retries on writes; local fallback per call.

    A write that still fails after retries lands in the local store and is logged as a
    dead letter (op and key only, never the record) so it can be replayed.
    """

    def __init__(
        self, primary: Any, fallback: LocalJsonStore, retries: int = 2, base_s: float = 0.1
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.retries, self.base_s = retries, base_s
        self.degraded = False

    @property
    def backend_name(self) -> str:
        return (
            f"{self.primary.backend_name}+fallback" if self.degraded else self.primary.backend_name
        )

    def __getattr__(self, name: str) -> Any:
        primary_fn = getattr(self.primary, name)
        fallback_fn = getattr(self.fallback, name)
        attempts = 1 + (self.retries if name in WRITE_OPS else 0)

        async def call(*args: Any, **kwargs: Any) -> Any:
            error = ""
            for attempt in range(attempts):
                try:
                    return await primary_fn(*args, **kwargs)
                except Exception as exc:
                    error = type(exc).__name__
                    if attempt + 1 < attempts:  # full jitter, bounded
                        await asyncio.sleep(random.uniform(0, self.base_s * 2**attempt))  # noqa: S311
            self.degraded = True
            METRICS.inc("crm_store_fallback_total", op=name)
            if name in WRITE_OPS:
                log.error(
                    "dead letter: %s failed after %d attempts (%s)",
                    name,
                    attempts,
                    error,
                    extra={"event_type": "dead_letter", "error": error},
                )
            else:
                log.warning("CRM primary failed on %s (%s); using local", name, error)
            return await fallback_fn(*args, **kwargs)

        return call


def build_store(settings: Settings) -> CrmStore:
    """Firestore when configured and importable, else the local JSON store."""
    if settings.use_local_store or not settings.gcp_project:
        return LocalJsonStore()
    try:
        from google.cloud import firestore

        client = firestore.AsyncClient(project=settings.gcp_project)
        return ResilientStore(FirestoreStore(client), LocalJsonStore())  # type: ignore[return-value]
    except Exception as exc:  # pragma: no cover - depends on GCP credentials
        log.warning("Firestore unavailable, using local JSON store: %s", type(exc).__name__)
        return LocalJsonStore()
