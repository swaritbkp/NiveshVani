"""One-shot Google Cloud bring-up for Nivesh Vaani (cross-platform: Windows, macOS, Linux).

    python scripts/gcp_up.py setup  --project MY_PROJECT   # auth, APIs, Firestore, secret, SA, seed
    python scripts/gcp_up.py deploy --project MY_PROJECT   # deploy + one smoke test + one live eval
    python scripts/gcp_up.py deploy --project MY_PROJECT --loop-minutes 30   # re-eval, max 3 loops

Location: --location (or GCP_LOCATION) sets the Vertex AI location, default us-central1;
asia-south1 and the "us" multi-region are also accepted. Cloud Run and Firestore use the
same region, except for "us", where they stay in us-central1.

Every gcloud command is printed before it runs. Nothing here spends beyond normal
pay-as-you-go usage of the enabled APIs; Cloud Run scales to zero (min instances 0).
By default deploy runs once and exits; a loop is opt-in and capped by --max-loops (3).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOCATION = "us-central1"
LOCATIONS = ("us-central1", "asia-south1", "us")
DEFAULT_MAX_LOOPS = 3
SERVICE = "nivesh-vaani"
SA_NAME = "nivesh-vaani-run"
SECRET = "nivesh-webhook-secret"  # noqa: S105 - Secret Manager name, not a value
DATASTORE = "nivesh-vaani-kb"
APIS = [
    "run.googleapis.com",
    "cloudbuild.googleapis.com",
    "artifactregistry.googleapis.com",
    "aiplatform.googleapis.com",
    "firestore.googleapis.com",
    "discoveryengine.googleapis.com",
    "texttospeech.googleapis.com",
    "secretmanager.googleapis.com",
]
ROLES = [
    "roles/aiplatform.user",
    "roles/datastore.user",
    "roles/discoveryengine.viewer",
    "roles/logging.logWriter",
]


def gcloud(*args: str, check: bool = True, capture: bool = False, stdin: str | None = None) -> str:
    exe = shutil.which("gcloud")
    if not exe:
        sys.exit("gcloud CLI not found: install the Google Cloud SDK first.")
    print("$ gcloud " + " ".join(args), flush=True)
    proc = subprocess.run([exe, *args], check=False, text=True, input=stdin, capture_output=capture)
    if check and proc.returncode != 0:
        sys.exit(f"gcloud failed ({proc.returncode}): {(proc.stderr or '')[-400:]}")
    return (proc.stdout or "").strip()


def py(*args: str, env: dict[str, str] | None = None) -> int:
    print("$ python " + " ".join(args), flush=True)
    return subprocess.run([sys.executable, *args], check=False, cwd=ROOT, env=env).returncode


def run_region(location: str) -> str:
    """Cloud Run / Firestore region for a Vertex AI location (multi-regions map to us-central1)."""
    return location if "-" in location else DEFAULT_LOCATION


def setup(project: str, location: str) -> None:
    region = run_region(location)
    if not gcloud(
        "auth", "list", "--filter=status:ACTIVE", "--format=value(account)", capture=True
    ):
        gcloud("auth", "login", "--update-adc")
    gcloud("config", "set", "project", project)
    gcloud("config", "set", "run/region", region)
    gcloud("auth", "application-default", "set-quota-project", project, check=False)
    gcloud("services", "enable", *APIS)
    db = ("firestore", "databases", "create", f"--location={region}", "--type=firestore-native")
    gcloud(*db, check=False)
    exists = gcloud(
        "secrets", "list", f"--filter=name:{SECRET}", "--format=value(name)", capture=True
    )
    if not exists:
        gcloud("secrets", "create", SECRET, "--replication-policy=automatic")
        gcloud("secrets", "versions", "add", SECRET, "--data-file=-", stdin=os.urandom(32).hex())
    sa = f"{SA_NAME}@{project}.iam.gserviceaccount.com"
    sa_create = ("iam", "service-accounts", "create", SA_NAME, "--display-name=Nivesh Vaani Run")
    gcloud(*sa_create, check=False)
    member = f"--member=serviceAccount:{sa}"
    for role in ROLES:
        bind = ("projects", "add-iam-policy-binding", project, member, f"--role={role}")
        gcloud(*bind, "--condition=None", "--quiet", capture=True)
    accessor = "--role=roles/secretmanager.secretAccessor"
    gcloud("secrets", "add-iam-policy-binding", SECRET, member, accessor, "--quiet", capture=True)
    env = {**os.environ, "GOOGLE_CLOUD_PROJECT": project}
    if py("scripts/seed_gcp.py", "--create-datastore", "--datastore-id", DATASTORE, env=env) != 0:
        sys.exit("seeding failed; fix the error above and re-run setup (it is idempotent)")
    print("\nSetup done. Next: python scripts/generate_sim_audio.py, then gcp_up.py deploy.")


LIVE_ENV_DEFAULTS = {
    "GEMINI_LIVE_VOICE": "Despina",
    "GEMINI_LIVE_LANGUAGE": "",  # native-audio Live rejects language_code: deploy sends "off"
    "GEMINI_THINKING_LEVEL": "",
    "LIVE_ENABLE_VAD_TUNING": "1",
    "VAD_START_SENSITIVITY": "LOW",
    "VAD_END_SENSITIVITY": "LOW",
    "VAD_PREFIX_PADDING_MS": "200",
    "VAD_SILENCE_DURATION_MS": "800",
    "LIVE_CUSTOM_VOCABULARY": "1",
    "LIVE_ENABLE_CONTEXT_UPDATES": "1",
    "LIVE_ENABLE_NON_BLOCKING_TOOLS": "1",
}


def live_env() -> dict[str, str]:
    """Live tuning env for Cloud Run: local overrides win; empty language becomes "off".

    Cloud Run always uses Vertex AI (GCP credits, service account); GEMINI_API_KEY is
    never forwarded. Gemini API mode is for local smoke-test latency benchmarking.
    """
    env = {"USE_VERTEXAI": "true"}
    for key, default in LIVE_ENV_DEFAULTS.items():
        fallback = os.getenv("LIVE_LANGUAGE_CODE", default) if "LANG" in key else default
        value = os.getenv(key, fallback).strip()
        if key == "GEMINI_LIVE_LANGUAGE" and not value:
            value = "off"
        if value:
            env[key] = value
    if os.getenv("USE_VERTEXAI", "true").strip().lower() in {"0", "false", "no", "off"}:
        print("note: USE_VERTEXAI=false is ignored for Cloud Run; it deploys on Vertex AI.")
    return env


def serving_config(project: str) -> str:
    return (
        f"projects/{project}/locations/global/collections/default_collection/"
        f"dataStores/{DATASTORE}/servingConfigs/default_search"
    )


def deploy(project: str, location: str, live_model: str, text_model: str) -> str:
    region = run_region(location)
    env_vars = {
        "MOCK_LIVE": "0",
        "USE_LOCAL_STORE": "0",
        "GOOGLE_CLOUD_PROJECT": project,
        "GOOGLE_CLOUD_LOCATION": location,
        "GEMINI_LIVE_MODEL": live_model,
        "GEMINI_TEXT_MODEL": text_model,
        "ADK_MODEL": text_model,
        "VERTEX_TEXT_LOCATION": os.getenv("VERTEX_TEXT_LOCATION", "global"),
        "MAX_DAILY_COST_INR": os.getenv("MAX_DAILY_COST_INR", "1500"),
        "MAX_SESSION_COST_INR": os.getenv("MAX_SESSION_COST_INR", "60"),
        "VERTEX_SEARCH_SERVING_CONFIG": serving_config(project),
        "ENABLE_EVAL_HOOKS": "1",
        "LOG_LEVEL": "INFO",
        **live_env(),
    }
    if reset_token := os.getenv("DEMO_RESET_TOKEN", "").strip():
        env_vars["DEMO_RESET_TOKEN"] = reset_token
    gcloud(
        "run",
        "deploy",
        SERVICE,
        "--source",
        str(ROOT),
        f"--region={region}",
        f"--project={project}",
        f"--service-account={SA_NAME}@{project}.iam.gserviceaccount.com",
        "--allow-unauthenticated",
        "--timeout=3600",
        "--session-affinity",
        "--concurrency=200",
        "--no-use-http2",
        "--min-instances=0",
        "--max-instances=3",
        "--cpu=1",
        "--memory=1Gi",
        "--set-env-vars=" + ",".join(f"{k}={v}" for k, v in env_vars.items()),
        f"--set-secrets=WEBHOOK_SECRET={SECRET}:latest",
        "--quiet",
    )
    url = gcloud(
        "run",
        "services",
        "describe",
        SERVICE,
        f"--region={region}",
        "--format=value(status.url)",
        capture=True,
    )
    gcloud(
        "run",
        "services",
        "update",
        SERVICE,
        f"--region={region}",
        "--quiet",
        f"--update-env-vars=ALLOWED_ORIGINS={url},SELF_BASE_URL={url}",
    )
    return url


def verify(project: str, location: str, url: str) -> int:
    env = {
        **os.environ,
        "MOCK_LIVE": "0",
        "GOOGLE_CLOUD_PROJECT": project,
        "GOOGLE_CLOUD_LOCATION": location,
        "VERTEX_SEARCH_SERVING_CONFIG": serving_config(project),
    }
    py("scripts/smoke_test_live.py", env=env)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "build" / "eval_history" / stamp
    out.mkdir(parents=True, exist_ok=True)
    code = py("scripts/run_eval_suite.py", "--base-url", url, "--out", str(out), env=env)
    report = json.loads((out / "eval_report.json").read_text(encoding="utf-8"))
    print(f"[{stamp}] live eval {report['passed']}/{report['total']} → {out}")
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nivesh Vaani GCP bring-up")
    parser.add_argument("action", choices=["setup", "deploy"])
    parser.add_argument("--project", default=os.getenv("GOOGLE_CLOUD_PROJECT", ""), required=False)
    parser.add_argument(
        "--location", default=os.getenv("GCP_LOCATION", DEFAULT_LOCATION), choices=LOCATIONS
    )
    parser.add_argument("--live-model", default=os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live"))
    parser.add_argument("--text-model", default=os.getenv("GEMINI_TEXT_MODEL", "gemini-3.8-flash"))
    parser.add_argument(
        "--loop-minutes",
        type=int,
        default=0,
        help="re-run the live eval every N minutes (default 0: run once and exit)",
    )
    parser.add_argument(
        "--max-loops",
        type=int,
        default=DEFAULT_MAX_LOOPS,
        help=f"hard cap on extra eval runs when looping (default {DEFAULT_MAX_LOOPS})",
    )
    args = parser.parse_args(argv)
    if not args.project:
        parser.error("--project (or GOOGLE_CLOUD_PROJECT) is required")
    if args.action == "setup":
        setup(args.project, args.location)
        return 0
    url = deploy(args.project, args.location, args.live_model, args.text_model)
    print(f"\nDeployed: {url}\n")
    code = verify(args.project, args.location, url)
    loops = max(0, args.max_loops) if args.loop_minutes > 0 else 0
    for i in range(loops):
        print(f"next live eval in {args.loop_minutes} min (loop {i + 1}/{loops})", flush=True)
        time.sleep(args.loop_minutes * 60)
        code = verify(args.project, args.location, url)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
