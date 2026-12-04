"""One-shot Google Cloud bring-up for Nivesh Vaani (cross-platform: Windows, macOS, Linux).

    python scripts/gcp_up.py setup  --project MY_PROJECT   # auth, APIs, Firestore, secret, SA, seed
    python scripts/gcp_up.py deploy --project MY_PROJECT   # Cloud Run deploy + smoke + live eval
    python scripts/gcp_up.py deploy --project MY_PROJECT --loop-minutes 30   # overnight eval loop

Every gcloud command is printed before it runs. Nothing here spends beyond normal
pay-as-you-go usage of the enabled APIs; Cloud Run scales to zero (min instances 0).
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
REGION = "us-central1"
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


def setup(project: str) -> None:
    if not gcloud(
        "auth", "list", "--filter=status:ACTIVE", "--format=value(account)", capture=True
    ):
        gcloud("auth", "login", "--update-adc")
    gcloud("config", "set", "project", project)
    gcloud("config", "set", "run/region", REGION)
    gcloud("auth", "application-default", "set-quota-project", project, check=False)
    gcloud("services", "enable", *APIS)
    gcloud(
        "firestore",
        "databases",
        "create",
        f"--location={REGION}",
        "--type=firestore-native",
        check=False,
    )
    exists = gcloud(
        "secrets", "list", f"--filter=name:{SECRET}", "--format=value(name)", capture=True
    )
    if not exists:
        gcloud("secrets", "create", SECRET, "--replication-policy=automatic")
        gcloud("secrets", "versions", "add", SECRET, "--data-file=-", stdin=os.urandom(32).hex())
    sa = f"{SA_NAME}@{project}.iam.gserviceaccount.com"
    gcloud(
        "iam",
        "service-accounts",
        "create",
        SA_NAME,
        "--display-name=Nivesh Vaani Cloud Run",
        check=False,
    )
    for role in ROLES:
        gcloud(
            "projects",
            "add-iam-policy-binding",
            project,
            f"--member=serviceAccount:{sa}",
            f"--role={role}",
            "--condition=None",
            "--quiet",
            capture=True,
        )
    gcloud(
        "secrets",
        "add-iam-policy-binding",
        SECRET,
        f"--member=serviceAccount:{sa}",
        "--role=roles/secretmanager.secretAccessor",
        "--quiet",
        capture=True,
    )
    env = {**os.environ, "GOOGLE_CLOUD_PROJECT": project}
    if py("scripts/seed_gcp.py", "--create-datastore", "--datastore-id", DATASTORE, env=env) != 0:
        sys.exit("seeding failed; fix the error above and re-run setup (it is idempotent)")
    print("\nSetup done. Next: python scripts/generate_sim_audio.py, then gcp_up.py deploy.")


def serving_config(project: str) -> str:
    return (
        f"projects/{project}/locations/global/collections/default_collection/"
        f"dataStores/{DATASTORE}/servingConfigs/default_search"
    )


def deploy(project: str, live_model: str, text_model: str) -> str:
    env_vars = {
        "MOCK_LIVE": "0",
        "USE_LOCAL_STORE": "0",
        "GOOGLE_CLOUD_PROJECT": project,
        "GOOGLE_CLOUD_LOCATION": REGION,
        "GEMINI_LIVE_MODEL": live_model,
        "GEMINI_TEXT_MODEL": text_model,
        "ADK_MODEL": text_model,
        "VERTEX_SEARCH_SERVING_CONFIG": serving_config(project),
        "ENABLE_EVAL_HOOKS": "1",
        "LOG_LEVEL": "INFO",
    }
    gcloud(
        "run",
        "deploy",
        SERVICE,
        "--source",
        str(ROOT),
        f"--region={REGION}",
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
        f"--region={REGION}",
        "--format=value(status.url)",
        capture=True,
    )
    gcloud(
        "run",
        "services",
        "update",
        SERVICE,
        f"--region={REGION}",
        "--quiet",
        f"--update-env-vars=ALLOWED_ORIGINS={url},SELF_BASE_URL={url}",
    )
    return url


def verify(project: str, url: str) -> int:
    env = {
        **os.environ,
        "MOCK_LIVE": "0",
        "GOOGLE_CLOUD_PROJECT": project,
        "GOOGLE_CLOUD_LOCATION": REGION,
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
    parser.add_argument("--live-model", default=os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live"))
    parser.add_argument("--text-model", default=os.getenv("GEMINI_TEXT_MODEL", "gemini-2.5-flash"))
    parser.add_argument(
        "--loop-minutes", type=int, default=0, help="re-run live eval every N minutes"
    )
    args = parser.parse_args(argv)
    if not args.project:
        parser.error("--project (or GOOGLE_CLOUD_PROJECT) is required")
    if args.action == "setup":
        setup(args.project)
        return 0
    url = deploy(args.project, args.live_model, args.text_model)
    print(f"\nDeployed: {url}\n")
    code = verify(args.project, url)
    while args.loop_minutes > 0:
        time.sleep(args.loop_minutes * 60)
        code = verify(args.project, url)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
