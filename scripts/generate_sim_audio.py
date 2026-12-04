"""Generate the Client Voice Simulator WAVs (16 kHz mono PCM16) into frontend/sim/.

Live mode (default) speaks the four Punjabi/Hinglish client beats with Google Cloud
Text-to-Speech (REST, Application Default Credentials). ``--offline`` writes
deterministic stdlib placeholders so the demo and tests run with no cloud access.
The Ludhiana traffic bed is always synthesised locally.

Usage:
    python scripts/generate_sim_audio.py --offline
    python scripts/generate_sim_audio.py --voice pa-IN-Wavenet-A   # needs gcloud ADC
"""

from __future__ import annotations

import argparse
import base64
import math
import os
import random
import struct
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.mock_live import BEATS  # noqa: E402

OUT_DIR = ROOT / "frontend" / "sim"
RATE = 16_000
FILES = {
    1: "beat1_goal_punjabi.wav",
    2: "beat2_objection_fd.wav",
    3: "beat3_pms_escalation.wav",
    4: "beat4_sip_confirm.wav",
}
TRAFFIC = "ambient_ludhiana_traffic.wav"
TTS_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"


def write_wav(path: Path, samples: list[float]) -> None:
    """Write float samples in [-1, 1] as 16 kHz mono PCM16."""
    frames = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32000)) for s in samples)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)


def placeholder_speech(text: str, seed: int) -> list[float]:
    """Speech-like syllable bursts (one per word) so VAD and the mixer have real energy."""
    rng = random.Random(seed)
    out: list[float] = [0.0] * int(RATE * 0.25)
    for _word in text.split():
        f0 = rng.uniform(150, 230)
        n = int(RATE * rng.uniform(0.16, 0.28))
        for i in range(n):
            env = math.sin(math.pi * i / n) ** 2
            t = i / RATE
            tone = sum(math.sin(2 * math.pi * f0 * k * t) / k for k in (1, 2, 3))
            out.append(0.32 * env * tone)
        out.extend([0.0] * int(RATE * rng.uniform(0.04, 0.09)))
    out.extend([0.0] * int(RATE * 0.4))
    return out


def traffic_bed(seconds: float = 8.0, seed: int = 7) -> list[float]:
    """Brown-ish road noise with two distant horn blips; loops cleanly at the ends."""
    rng = random.Random(seed)
    n = int(RATE * seconds)
    out, level = [], 0.0
    for i in range(n):
        level = 0.995 * level + 0.02 * rng.uniform(-1, 1)
        sample = level * 2.2
        for start in (1.6, 5.1):
            t = i / RATE - start
            if 0 <= t < 0.35:
                sample += 0.12 * math.sin(2 * math.pi * 415 * t) * math.sin(math.pi * t / 0.35)
        out.append(sample)
    fade = int(RATE * 0.2)
    for i in range(fade):
        out[i] *= i / fade
        out[-1 - i] *= i / fade
    return out


def synthesize(text: str, voice: str, language: str) -> bytes:  # pragma: no cover - network
    """Call Cloud TTS and return a LINEAR16 WAV (header included) at 16 kHz."""
    import google.auth
    import google.auth.transport.requests
    import httpx

    creds, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    headers = {"Authorization": f"Bearer {creds.token}"}
    quota = os.getenv("GOOGLE_CLOUD_PROJECT") or project
    if quota:
        headers["x-goog-user-project"] = quota
    body = {
        "input": {"text": text},
        "voice": {"languageCode": language, **({"name": voice} if voice else {})},
        "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": RATE, "speakingRate": 0.95},
    }
    resp = httpx.post(TTS_URL, json=body, headers=headers, timeout=30)
    if resp.status_code == 400 and voice:
        print(f"voice {voice!r} rejected; retrying with language default", file=sys.stderr)
        body["voice"] = {"languageCode": language}
        resp = httpx.post(TTS_URL, json=body, headers=headers, timeout=30)
    resp.raise_for_status()
    return base64.b64decode(resp.json()["audioContent"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", help="stdlib placeholders, no cloud")
    parser.add_argument("--voice", default=os.getenv("TTS_VOICE_PA", "pa-IN-Wavenet-A"))
    parser.add_argument("--language", default=os.getenv("TTS_LANGUAGE", "pa-IN"))
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for beat, name in FILES.items():
        path = args.out / name
        if args.offline:
            write_wav(path, placeholder_speech(BEATS[beat], seed=beat))
        else:  # pragma: no cover - network
            path.write_bytes(synthesize(BEATS[beat], args.voice, args.language))
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    write_wav(args.out / TRAFFIC, traffic_bed())
    print(f"wrote traffic bed ({'offline' if args.offline else 'local synth'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
