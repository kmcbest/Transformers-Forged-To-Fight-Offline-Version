import asyncio
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import edge_tts

SAMPLE_TEXT = (
    "Hello everyone. Today I want to introduce the Public Beta of Transformers: "
    "Forged to Fight Offline Revival — a ready-to-play standalone APK combining "
    "both Museum Edition and Progression Edition, powered by an embedded local Go server."
)

VOICES = [
    "en-US-AndrewMultilingualNeural",
    "en-US-BrianNeural",
    "en-US-GuyNeural",
    "en-GB-RyanNeural",
]


async def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out_dir = root / "deck" / "voice_samples"
    out_dir.mkdir(parents=True, exist_ok=True)

    for voice in VOICES:
        out_path = out_dir / f"{voice}.mp3"
        print(f"[TTS Sample] Generating {voice} -> {out_path.name} ...")
        communicate = edge_tts.Communicate(SAMPLE_TEXT, voice=voice, rate="+0%")
        await communicate.save(str(out_path))
    print("All 4 Edge-TTS voice samples generated successfully.")


if __name__ == "__main__":
    asyncio.run(main())
