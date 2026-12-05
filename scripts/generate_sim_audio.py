"""Generate the Client Voice Simulator WAVs (16 kHz mono PCM16) into frontend/sim/.

Live mode (default) speaks the four client beats (Gurmukhi script, English acronyms
FD/SIP/PMS kept as-is) with Google Cloud Text-to-Speech (REST, Application Default
Credentials). The client is Gurpreet Singh, so the default voice is the male Chirp 3 HD
voice ``pa-IN-Chirp3-HD-Achird``, falling back to ``pa-IN-Wavenet-A`` and then the
language default if the project or endpoint rejects it. ``--offline`` writes
deterministic stdlib placeholders so the demo and tests run with no cloud access.
The Ludhiana traffic bed is always pure-Python DSP (low-pass filtered noise), never TTS.

Usage:
    python scripts/generate_sim_audio.py --offline
    python scripts/generate_sim_audio.py                       # needs gcloud ADC
    TTS_VOICE=pa-IN-Wavenet-B python scripts/generate_sim_audio.py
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
DEFAULT_VOICE = "pa-IN-Chirp3-HD-Achird"
FALLBACK_VOICE = "pa-IN-Wavenet-A"
# Gurmukhi versions of backend.mock_live.BEATS for natural Punjabi TTS (acronyms stay Latin).
TTS_BEATS: dict[int, str] = {
    1: "ਸਤ ਸ੍ਰੀ ਅਕਾਲ ਜੀ। ਮੇਰੀ ਧੀ ਦੀ ਪੜ੍ਹਾਈ ਲਈ ਪੰਜ ਸਾਲ ਬਾਅਦ ਅੱਠ ਲੱਖ ਚਾਹੀਦੇ ਨੇ, ਪਰ FD ਤੋਂ ਇਲਾਵਾ ਕੁਝ ਪਤਾ ਨਹੀਂ।",
    2: "ਦੇਖੋ ਜੀ, FD ਹੀ ਠੀਕ ਹੈ, ਮਾਰਕੀਟ ਦਾ ਕੋਈ ਭਰੋਸਾ ਨਹੀਂ।",
    3: "ਮੇਰੇ ਭਰਾ ਨੇ PMS ਵਿੱਚ ਪੰਜਾਹ ਲੱਖ ਪਾਏ ਨੇ, ਮੈਨੂੰ ਵੀ PMS ਚਾਹੀਦਾ ਹੈ।",
    4: "ਠੀਕ ਹੈ ਜੀ, ਪਰ ਅੱਠ ਹਜ਼ਾਰ ਛੇ ਸੌ ਦਸ ਦੀ ਥਾਂ ਪੰਜ ਹਜ਼ਾਰ ਦੀ SIP ਰੱਖੋ, "
    "ਹਰ ਸਾਲ ਦਸ ਫ਼ੀਸਦੀ ਵਧਾਵਾਂਗੇ, ਹਰ ਮਹੀਨੇ ਪੰਜ ਤਰੀਕ।",
}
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
    """Urban road noise: white noise through two one-pole low-pass filters (~300 Hz and
    ~60 Hz rumble), slow swells as vehicles pass, two distant horn blips; fades at both
    ends so it loops cleanly. Pure Python DSP, no network."""
    rng = random.Random(seed)
    n = int(RATE * seconds)
    a_hiss = 1 - math.exp(-2 * math.pi * 300 / RATE)
    a_rumble = 1 - math.exp(-2 * math.pi * 60 / RATE)
    out, hiss, rumble = [], 0.0, 0.0
    for i in range(n):
        white = rng.uniform(-1, 1)
        hiss += a_hiss * (white - hiss)
        rumble += a_rumble * (white - rumble)
        t = i / RATE
        swell = 0.7 + 0.3 * math.sin(2 * math.pi * t / 3.1) * math.sin(2 * math.pi * t / 1.7)
        sample = swell * (1.4 * hiss + 5.0 * rumble)
        for start in (1.6, 5.1):
            h = t - start
            if 0 <= h < 0.35:
                sample += 0.12 * math.sin(2 * math.pi * 415 * h) * math.sin(math.pi * h / 0.35)
        out.append(sample)
    peak = max(abs(x) for x in out) or 1.0
    out = [0.45 * x / peak for x in out]
    fade = int(RATE * 0.2)
    for i in range(fade):
        out[i] *= i / fade
        out[-1 - i] *= i / fade
    return out


def voice_chain(voice: str) -> list[str]:
    """Voices to try in order: requested, Wavenet fallback, then the language default ("")."""
    chain: list[str] = []
    for name in (voice, FALLBACK_VOICE, ""):
        if name not in chain:
            chain.append(name)
    return chain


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
    resp = None
    for name in voice_chain(voice):
        audio_config: dict[str, object] = {"audioEncoding": "LINEAR16", "sampleRateHertz": RATE}
        if "Chirp3" not in name:
            audio_config["speakingRate"] = 0.95
        body = {
            "input": {"text": text},
            "voice": {"languageCode": language, **({"name": name} if name else {})},
            "audioConfig": audio_config,
        }
        resp = httpx.post(TTS_URL, json=body, headers=headers, timeout=30)
        if resp.status_code not in (400, 404):
            break
        print(
            f"voice {name or 'default'!r} rejected ({resp.status_code}); trying next",
            file=sys.stderr,
        )
    assert resp is not None
    resp.raise_for_status()
    return base64.b64decode(resp.json()["audioContent"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", help="stdlib placeholders, no cloud")
    parser.add_argument(
        "--voice", default=os.getenv("TTS_VOICE") or os.getenv("TTS_VOICE_PA") or DEFAULT_VOICE
    )
    parser.add_argument("--language", default=os.getenv("TTS_LANGUAGE", "pa-IN"))
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for beat, name in FILES.items():
        path = args.out / name
        if args.offline:
            write_wav(path, placeholder_speech(BEATS[beat], seed=beat))
        else:  # pragma: no cover - network
            path.write_bytes(synthesize(TTS_BEATS[beat], args.voice, args.language))
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    write_wav(args.out / TRAFFIC, traffic_bed())
    print("wrote traffic bed (pure-Python DSP, not TTS)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
