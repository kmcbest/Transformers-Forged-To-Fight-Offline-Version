import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import edge_tts


def load_slides_data(deck_dir: Path) -> list[dict]:
    """Use Node.js to evaluate deck/slides_data.js cleanly as the single source of truth."""
    js_path = (deck_dir / "slides_data.js").resolve()
    node_code = (
        f"global.window = {{}}; "
        f"require({json.dumps(str(js_path))}); "
        f"process.stdout.write(JSON.stringify(global.window.SLIDES_DATA));"
    )
    res = subprocess.run(
        ["node", "-e", node_code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(res.stdout)


def probe_duration_sec(audio_path: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return float(res.stdout.strip())


def format_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


async def synthesize_slide(slide: dict, out_mp3: Path, voice: str, rate: str) -> list[dict]:
    """Generate MP3 and collect word/sentence boundary timings for SRT subtitles."""
    communicate = edge_tts.Communicate(slide["narrationEn"], voice=voice, rate=rate)
    submaker = edge_tts.SubMaker()
    cues: list[dict] = []

    with open(out_mp3, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "SentenceBoundary":
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                cues.append({
                    "start": start_s,
                    "end": start_s + dur_s,
                    "text": chunk["text"].strip(),
                })
            elif chunk["type"] == "WordBoundary":
                submaker.feed(chunk)

    return cues


async def main() -> None:
    parser = argparse.ArgumentParser(description="Generate per-slide Edge-TTS audio & SRT subtitles.")
    parser.add_argument("--voice", default="en-US-BrianNeural", help="Edge-TTS voice ID")
    parser.add_argument("--rate", default="+0%", help="Speech rate, e.g. -5% or +5%")
    parser.add_argument("--pause", type=float, default=0.8, help="Trailing pause seconds per slide")
    parser.add_argument("--force", action="store_true", help="Regenerate all slides ignoring cache")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    deck_dir = root / "deck"
    audio_dir = deck_dir / "audio"
    out_dir = root / "output"
    audio_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = audio_dir / "manifest.json"
    prev_slides = {}
    if manifest_path.is_file() and not args.force:
        try:
            with open(manifest_path, "r", encoding="utf-8", errors="replace") as f:
                prev_data = json.load(f)
                prev_slides = prev_data.get("slides", {})
        except Exception:
            prev_slides = {}

    slides = load_slides_data(deck_dir)
    manifest = {
        "voice": args.voice,
        "rate": args.rate,
        "pause_sec": args.pause,
        "slides": {},
        "total_duration_sec": 0.0,
    }

    srt_entries: list[str] = []
    srt_idx = 1
    timeline_offset = 0.0

    for slide in slides:
        sid = slide["id"]
        mp3_name = f"{sid}.mp3"
        mp3_path = audio_dir / mp3_name
        cache_key = hashlib.sha256(
            f"{args.voice}|{args.rate}|{slide['narrationEn']}".encode("utf-8")
        ).hexdigest()[:16]

        prev = prev_slides.get(sid)
        if prev and prev.get("cache_key") == cache_key and mp3_path.is_file() and "cues" in prev:
            print(f"[TTS] {sid} (cached)")
            cues = prev["cues"]
            dur = float(prev["audio_duration_sec"])
        else:
            print(f"[TTS] {sid} ({args.voice}, {args.rate}) ...")
            cues = await synthesize_slide(slide, mp3_path, args.voice, args.rate)
            dur = probe_duration_sec(mp3_path)

        slot_dur = round(dur + args.pause, 3)

        manifest["slides"][sid] = {
            "audio_file": mp3_name,
            "audio_duration_sec": round(dur, 3),
            "duration_sec": slot_dur,
            "cache_key": cache_key,
            "cues": cues,
        }

        if cues:
            for c in cues:
                srt_entries.append(
                    f"{srt_idx}\n"
                    f"{format_srt_time(timeline_offset + c['start'])} --> "
                    f"{format_srt_time(timeline_offset + c['end'])}\n"
                    f"{c['text']}\n"
                )
                srt_idx += 1
        else:
            srt_entries.append(
                f"{srt_idx}\n"
                f"{format_srt_time(timeline_offset)} --> "
                f"{format_srt_time(timeline_offset + dur)}\n"
                f"{slide['narrationEn']}\n"
            )
            srt_idx += 1

        timeline_offset += slot_dur

    manifest["total_duration_sec"] = round(timeline_offset, 3)

    manifest_path = audio_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8", errors="replace") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    srt_path = out_dir / "subtitles.srt"
    with open(srt_path, "w", encoding="utf-8", errors="replace") as f:
        f.write("\n".join(srt_entries))

    print(f"\nDone! Total duration: {manifest['total_duration_sec']:.1f}s ({manifest['total_duration_sec']/60:.2f} min)")
    print(f"Manifest: {manifest_path}")
    print(f"Subtitles: {srt_path}")


if __name__ == "__main__":
    asyncio.run(main())
