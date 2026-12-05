"""Regenerate the 100% synthetic demo dataset in data/ (deterministic, seed 42).

Usage: python scripts/build_synthetic_data.py
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

try:
    from scripts.synthetic_audit import audit_fields
    from scripts.synthetic_ic import ic_fields
    from scripts.synthetic_tough import tough_fields
    from scripts.synthetic_wealth import wealth_fields
except ModuleNotFoundError:  # run as `python scripts/build_synthetic_data.py`
    from synthetic_audit import audit_fields  # type: ignore[no-redef]
    from synthetic_ic import ic_fields  # type: ignore[no-redef]
    from synthetic_tough import tough_fields  # type: ignore[no-redef]
    from synthetic_wealth import wealth_fields  # type: ignore[no-redef]

DATA = Path(__file__).resolve().parent.parent / "data"

CLIENTS = [
    ("C001", "Gurpreet Singh", "Gurpreet S.", "Ludhiana", "pa", 42, "Moderate", "Textile trader"),
    ("C002", "Harpreet Kaur", "Harpreet K.", "Jalandhar", "pa", 37, "Moderately High", "Teacher"),
    ("C003", "Rajinder Pal", "Rajinder P.", "Amritsar", "pa", 55, "Conservative", "Retired clerk"),
    ("C004", "Simranjeet Kaur", "Simranjeet K.", "Patiala", "pa", 31, "High", "Doctor"),
    ("C005", "Manpreet Sandhu", "Manpreet S.", "Bathinda", "pa", 46, "Moderate", "Farmer"),
    ("C006", "Kuldeep Saini", "Kuldeep S.", "Ambala", "hi-en", 39, "Moderate", "Shop owner"),
    ("C007", "Neha Garg", "Neha G.", "Kurukshetra", "hi-en", 34, "Moderately High", "Bank clerk"),
    ("C008", "Amandeep Brar", "Amandeep B.", "Moga", "pa", 28, "High", "IT engineer"),
    (
        "C009",
        "Ravinder Malik",
        "Ravinder M.",
        "Yamunanagar",
        "hi-en",
        51,
        "Conservative",
        "Contractor",
    ),
    ("C010", "Jaspreet Gill", "Jaspreet G.", "Mohali", "pa", 44, "Moderately High", "Govt officer"),
]
OBJECTIONS = [
    "FD is enough",
    "Market fall fear",
    "Lock-in worry",
    "Fees / commission",
    "Need to ask spouse",
]
OBJ_WEIGHTS = [9, 7, 4, 3, 5]
PRODUCTS = [
    "fs_flexi_cap",
    "fs_balanced_advantage",
    "fs_child_education",
    "fs_elss",
    "fs_large_cap_index",
]
GOALS = ["Child education", "Daughter's wedding", "Retirement", "House down payment", "Tax saving"]


def build() -> None:
    rng = random.Random(42)
    clients = [
        {
            "client_id": cid,
            "name": name,
            "display_name": short,
            "city": city,
            "preferred_language": lang,
            "age": age,
            "risk_profile": risk,
            "occupation": job,
            "phone_masked": f"XXXXXX{1000 + i * 37:04d}",
            "existing_fd_inr": rng.choice([200000, 350000, 500000, 800000, 1200000]),
            "kyc_status": "KYC verified (synthetic)",
            "synthetic": True,
        }
        for i, (cid, name, short, city, lang, age, risk, job) in enumerate(CLIENTS)
    ]
    wealth_rng = random.Random(7)  # separate stream: meetings stay byte-identical
    for client in clients:
        client.update(wealth_fields(client, wealth_rng))
        client.update(ic_fields(client))
        audit_fields(client)
        tough_fields(client)
        fds = [h for h in client["existing_holdings"] if h["instrument_type"] == "bank_fd"]
        client["existing_fd_inr"] = sum(h["current_value_inr"] for h in fds)
    meetings = []
    start = date(2026, 10, 1)
    for n in range(40):
        client = clients[n % len(clients)]
        day = start + timedelta(days=rng.randint(0, 62))
        objections = sorted(set(rng.choices(OBJECTIONS, weights=OBJ_WEIGHTS, k=rng.randint(1, 2))))
        stage = rng.choice(["P", "I", "N", "N", "READBACK"])
        meetings.append(
            {
                "meeting_id": f"M{n + 1:03d}",
                "client_id": client["client_id"],
                "city": client["city"],
                "date": day.isoformat(),
                "goal": rng.choice(GOALS),
                "stage_reached": stage,
                "objections": objections,
                "product_discussed": rng.choice(PRODUCTS),
                "sip_amount_inr": rng.choice([0, 1000, 2000, 2500, 3000, 5000]),
                "follow_up_due": (day + timedelta(days=rng.choice([3, 7, 14]))).isoformat(),
                "follow_up_done": rng.random() < 0.55,
                "distributor": rng.choice(
                    ["MFD Partner A (synthetic)", "MFD Partner B (synthetic)"]
                ),
                "synthetic": True,
            }
        )
    (DATA / "clients.json").write_text(json.dumps(clients, indent=2, ensure_ascii=False) + "\n")
    (DATA / "meetings.json").write_text(json.dumps(meetings, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {len(clients)} clients and {len(meetings)} meetings to {DATA}")


if __name__ == "__main__":
    build()
