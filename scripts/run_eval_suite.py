"""34-scenario evaluation harness for Nivesh Vaani.

--offline  : runs the real FastAPI app in-process with the mock engine (MOCK_LIVE=1).
--base-url : runs the same scenarios against a deployed service (live Gemini or mock).
             Scenarios 9-11 use fault-injection probes that need ENABLE_EVAL_HOOKS=1 on the
             service (gcp_up.py deploy sets it).
Writes eval_report.json and eval_report.md (Markdown table for the README).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.eval_adoption_scenarios import ADOPTION_SCENARIOS  # noqa: E402
from scripts.eval_canvas_scenarios import CANVAS_SCENARIOS  # noqa: E402
from scripts.eval_drivers import OfflineDriver, RemoteDriver  # noqa: E402
from scripts.eval_gold_scenarios import GOLD_SCENARIOS  # noqa: E402
from scripts.eval_product_scenarios import PRODUCT_SCENARIOS  # noqa: E402
from scripts.eval_scenarios import SCENARIOS as BASE_SCENARIOS  # noqa: E402
from scripts.eval_tough_cases import TOUGH_SCENARIOS  # noqa: E402
from scripts.eval_wealth_scenarios import WEALTH_SCENARIOS  # noqa: E402

SCENARIOS = (
    BASE_SCENARIOS
    + WEALTH_SCENARIOS
    + CANVAS_SCENARIOS
    + GOLD_SCENARIOS
    + PRODUCT_SCENARIOS
    + ADOPTION_SCENARIOS
    + TOUGH_SCENARIOS
)


def run(driver: Any, only: set[int] | None = None) -> dict[str, Any]:
    """Run every scenario (or the ids in `only`); a crashing scenario counts as failed."""
    rows = []
    for i, (title, fn) in enumerate(SCENARIOS, 1):
        if only and i not in only:
            continue
        start = time.perf_counter()
        try:
            ok, detail = fn(driver)
        except Exception as exc:
            ok, detail = False, f"error: {type(exc).__name__}: {exc}"[:200]
        ms = round((time.perf_counter() - start) * 1000, 1)
        rows.append(
            {"id": i, "scenario": title, "passed": bool(ok), "detail": detail, "duration_ms": ms}
        )
    passed = sum(r["passed"] for r in rows)
    return {"mode": driver.name, "passed": passed, "total": len(rows), "scenarios": rows}


def markdown(report: dict[str, Any]) -> str:
    lines = [
        f"**Eval ({report['mode']}): {report['passed']}/{report['total']} passed**",
        "",
        "| # | Scenario | Result | Evidence |",
        "|---|---|---|---|",
    ]
    for r in report["scenarios"]:
        detail = r["detail"].replace("|", "/")
        mark = "✅" if r["passed"] else "❌"
        lines.append(f"| {r['id']} | {r['scenario']} | {mark} | {detail} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nivesh Vaani 30-scenario eval")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--offline", action="store_true")
    group.add_argument("--base-url")
    parser.add_argument("--out", type=Path, default=ROOT)
    parser.add_argument("--only", default="", help="comma-separated scenario ids, e.g. 3,12")
    args = parser.parse_args(argv)
    only = {int(x) for x in args.only.split(",") if x.strip()} or None
    driver = OfflineDriver() if args.offline else RemoteDriver(args.base_url)
    report = run(driver, only)
    (args.out / "eval_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    (args.out / "eval_report.md").write_text(markdown(report), encoding="utf-8")
    print(markdown(report))
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
