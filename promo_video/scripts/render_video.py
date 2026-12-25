import argparse
import functools
import http.server
import json
import shutil
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from playwright.sync_api import sync_playwright


def load_slides_data(deck_dir: Path) -> list[dict]:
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


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_static_server(root_dir: Path):
    handler = functools.partial(QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def run_ffmpeg(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("FFmpeg failed:", " ".join(cmd), file=sys.stderr)
        print(res.stderr[-2000:], file=sys.stderr)
        sys.exit(res.returncode)


def has_real_video_slot(root: Path, slide: dict) -> bool:
    slot = slide.get("mediaSlot")
    if not slot or slot.get("kind") != "video":
        return False
    playlist = slot.get("playlist")
    if isinstance(playlist, list) and playlist:
        return any((root / "media_slots" / fname).is_file() for fname in playlist)
    return (root / "media_slots" / slot["file"]).is_file()


def main() -> None:
    parser = argparse.ArgumentParser(description="Render 1080p YouTube MP4 from HTML slides + Edge-TTS audio.")
    parser.add_argument("--fps", type=int, default=30, help="Output video FPS (default 30)")
    parser.add_argument("--burn-subtitles", action="store_true", help="Burn subtitles.srt into video")
    parser.add_argument("--out", default="tftf_revival_intro_en.mp4", help="Output filename inside output/")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    deck_dir = root / "deck"
    audio_dir = deck_dir / "audio"
    manifest_path = audio_dir / "manifest.json"
    if not manifest_path.is_file():
        print("ERROR: deck/audio/manifest.json not found. Run scripts/generate_tts.py first!", file=sys.stderr)
        sys.exit(1)

    with open(manifest_path, "r", encoding="utf-8", errors="replace") as f:
        manifest = json.load(f)

    slides = load_slides_data(deck_dir)
    out_dir = root / "output"
    tmp_dir = out_dir / "_tmp_render"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_static_server(root)
    segment_paths: list[Path] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            for idx, slide in enumerate(slides):
                sid = slide["id"]
                info = manifest["slides"][sid]
                dur = float(info["duration_sec"])
                audio_file = audio_dir / info["audio_file"]
                seg_out = tmp_dir / f"{idx:02d}_{sid}.mp4"
                url = f"http://127.0.0.1:{port}/deck/index.html?render=1&slide={idx}"

                if has_real_video_slot(root, slide):
                    print(f"[Render {idx+1}/{len(slides)}] {sid} (LIVE VIDEO SLOT, {dur:.1f}s) ...")
                    rec_dir = tmp_dir / f"rec_{idx:02d}"
                    rec_dir.mkdir(exist_ok=True)
                    ctx = browser.new_context(
                        viewport={"width": 1920, "height": 1080},
                        record_video_dir=str(rec_dir),
                        record_video_size={"width": 1920, "height": 1080},
                    )
                    page = ctx.new_page()
                    page.goto(url, wait_until="networkidle")
                    time.sleep(dur + 0.5)
                    raw_video = Path(page.video.path())
                    ctx.close()

                    run_ffmpeg([
                        "ffmpeg", "-y",
                        "-i", str(raw_video),
                        "-i", str(audio_file),
                        "-t", f"{dur:.3f}",
                        "-vf", f"scale=1920:1080,fps={args.fps},fade=t=in:st=0:d=0.35,fade=t=out:st={max(0.0, dur-0.35):.3f}:d=0.35",
                        "-af", f"apad=whole_dur={dur:.3f}",
                        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                        "-shortest",
                        str(seg_out),
                    ])
                else:
                    print(f"[Render {idx+1}/{len(slides)}] {sid} (CRISP 1080p STILL, {dur:.1f}s) ...")
                    ctx = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
                    page = ctx.new_page()
                    page.goto(url, wait_until="networkidle")
                    page.wait_for_timeout(600)
                    png_path = tmp_dir / f"{idx:02d}_{sid}.png"
                    page.screenshot(path=str(png_path))
                    ctx.close()

                    run_ffmpeg([
                        "ffmpeg", "-y",
                        "-loop", "1", "-framerate", str(args.fps), "-i", str(png_path),
                        "-i", str(audio_file),
                        "-t", f"{dur:.3f}",
                        "-vf", f"scale=1920:1080,fade=t=in:st=0:d=0.35,fade=t=out:st={max(0.0, dur-0.35):.3f}:d=0.35",
                        "-af", f"apad=whole_dur={dur:.3f}",
                        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                        str(seg_out),
                    ])

                segment_paths.append(seg_out)

            browser.close()
    finally:
        httpd.shutdown()

    concat_list = tmp_dir / "concat.txt"
    with open(concat_list, "w", encoding="utf-8", errors="replace") as f:
        for sp in segment_paths:
            f.write(f"file '{sp.resolve().as_posix()}'\n")

    final_mp4 = out_dir / args.out
    if args.burn_subtitles and (out_dir / "subtitles.srt").is_file():
        merged = tmp_dir / "merged_nosub.mp4"
        run_ffmpeg([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c", "copy", str(merged),
        ])
        srt_escaped = str((out_dir / "subtitles.srt").resolve()).replace("\\", "/").replace(":", "\\:")
        run_ffmpeg([
            "ffmpeg", "-y", "-i", str(merged),
            "-vf", f"subtitles='{srt_escaped}':force_style='FontName=Segoe UI,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=1.5,MarginV=36'",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            str(final_mp4),
        ])
    else:
        run_ffmpeg([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c", "copy", str(final_mp4),
        ])

    print(f"\nVideo rendered successfully: {final_mp4}")
    print(f"YouTube SRT subtitles:     {out_dir / 'subtitles.srt'}")


if __name__ == "__main__":
    main()
