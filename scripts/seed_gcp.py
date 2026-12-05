"""Seed Google Cloud with the synthetic demo data.

1. Firestore (Native mode): 10 clients + 40 meetings into `clients` and `meetings`.
2. Vertex AI Search: writes build/vertex_search_docs.jsonl (26 core wealth docs plus
   supplementary factsheets) and,
   with --create-datastore, creates a structured data store in `global` and imports
   the docs inline (REST, Application Default Credentials). Prints the serving config
   to export as VERTEX_SEARCH_SERVING_CONFIG.

All data is synthetic (seed 42). Usage:
    python scripts/seed_gcp.py --dry-run
    GOOGLE_CLOUD_PROJECT=my-proj python scripts/seed_gcp.py --create-datastore
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.knowledge import load_docs  # noqa: E402

DATA = ROOT / "data"
BUILD = ROOT / "build"
DE_API = "https://discoveryengine.googleapis.com/v1"


def search_documents() -> list[dict[str, Any]]:
    """Knowledge docs as Discovery Engine structured documents."""
    return [
        {
            "id": d.doc_id,
            "structData": {
                "title": d.title,
                "category": d.category,
                "sebi_mfd_scope": d.sebi_mfd_scope,
                "bilingual_keywords": d.keywords,
                "wisdom_principles": d.wisdom_principles,
                "text": d.text[:9000],
            },
        }
        for d in load_docs()
    ]


def write_jsonl(docs: list[dict[str, Any]]) -> Path:
    BUILD.mkdir(exist_ok=True)
    path = BUILD / "vertex_search_docs.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for doc in docs:
            fh.write(
                json.dumps({"id": doc["id"], "jsonData": json.dumps(doc["structData"])}) + "\n"
            )
    return path


def seed_firestore(project: str) -> dict[str, int]:  # pragma: no cover - needs GCP
    from google.cloud import firestore

    db = firestore.Client(project=project)
    counts = {}
    for name, key in (("clients", "client_id"), ("meetings", "meeting_id")):
        rows = json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
        batch = db.batch()
        for row in rows:
            batch.set(db.collection(name).document(row[key]), row)
        batch.commit()
        counts[name] = len(rows)
    return counts


def _session(project: str) -> Any:  # pragma: no cover - needs GCP
    import google.auth
    import google.auth.transport.requests
    import httpx

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    headers = {"Authorization": f"Bearer {creds.token}", "x-goog-user-project": project}
    return httpx.Client(headers=headers, timeout=60)


def create_datastore(
    project: str, store_id: str, docs: list[dict[str, Any]]
) -> str:  # pragma: no cover
    """Create the data store (idempotent) and import docs inline. Returns the serving config."""
    base = f"{DE_API}/projects/{project}/locations/global/collections/default_collection"
    http = _session(project)
    resp = http.post(
        f"{base}/dataStores",
        params={"dataStoreId": store_id},
        json={
            "displayName": "Nivesh Vaani knowledge (synthetic)",
            "industryVertical": "GENERIC",
            "solutionTypes": ["SOLUTION_TYPE_SEARCH"],
            "contentConfig": "NO_CONTENT",
        },
    )
    if resp.status_code == 409:
        print(f"data store {store_id} already exists")
    else:
        resp.raise_for_status()
        print("data store creation started; waiting 20s for it to become usable")
        time.sleep(20)
    imp = http.post(
        f"{base}/dataStores/{store_id}/branches/default_branch/documents:import",
        json={"inlineSource": {"documents": docs}, "reconciliationMode": "INCREMENTAL"},
    )
    imp.raise_for_status()
    print(f"import operation: {imp.json().get('name')}")
    return (
        f"projects/{project}/locations/global/collections/default_collection/"
        f"dataStores/{store_id}/servingConfigs/default_search"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed Firestore + Vertex AI Search")
    parser.add_argument("--project", default=os.getenv("GOOGLE_CLOUD_PROJECT", ""))
    parser.add_argument("--dry-run", action="store_true", help="write JSONL only, touch no cloud")
    parser.add_argument("--create-datastore", action="store_true")
    parser.add_argument("--datastore-id", default="nivesh-vaani-kb")
    parser.add_argument("--skip-firestore", action="store_true")
    args = parser.parse_args(argv)

    docs = search_documents()
    path = write_jsonl(docs)
    print(f"wrote {len(docs)} search docs to {path.relative_to(ROOT)}")
    if args.dry_run:
        clients = json.loads((DATA / "clients.json").read_text(encoding="utf-8"))
        meetings = json.loads((DATA / "meetings.json").read_text(encoding="utf-8"))
        print(f"dry run: would seed {len(clients)} clients and {len(meetings)} meetings")
        return 0
    if not args.project:
        print("Set GOOGLE_CLOUD_PROJECT or pass --project.", file=sys.stderr)
        return 2
    if not args.skip_firestore:  # pragma: no cover - needs GCP
        print(f"firestore seeded: {seed_firestore(args.project)}")
    if args.create_datastore:  # pragma: no cover - needs GCP
        serving = create_datastore(args.project, args.datastore_id, docs)
        print("Indexing takes a few minutes. Then export:")
        print(f"  export VERTEX_SEARCH_SERVING_CONFIG={serving}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
