"""One-command 1080p Demo MP4 recorder for LoadLedger (Headless Chrome + FFmpeg)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

from loadledger.server import DOCS_DIR, make_handler

ROOT = Path(__file__).resolve().parent.parent
OUT_MP4 = ROOT / "artifacts" / "loadledger-demo-1080p.mp4"


def main() -> None:
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    ffmpeg = shutil.which("ffmpeg")
    if not chrome or not ffmpeg:
        raise SystemExit("Requires google-chrome/chromium and ffmpeg in PATH.")

    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(DOCS_DIR))
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}/index.html"

    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            shots = [
                ("01_overview.png", "1920,1080", 0, "LoadLedger - Honest Strength Analytics for Hevy API v1 (DEMO_REPLAY)"),
                ("02_charts.png", "1920,2100", 820, "Uncertainty-Aware e1RM + Theil-Sen Plateau & EWMA ACWR Fatigue Matrix"),
                ("03_honesty_routine.png", "1920,3000", 1680, "Data-Honesty Audit Ledger & User-Confirmed POST /v1/routines Builder"),
            ]
            clip_paths: list[Path] = []
            for idx, (fname, win_size, y_offset, caption) in enumerate(shots):
                raw_png = tmp_dir / fname
                subprocess.run(
                    [
                        chrome,
                        "--headless=new",
                        "--disable-gpu",
                        "--no-sandbox",
                        "--hide-scrollbars",
                        f"--window-size={win_size}",
                        f"--screenshot={raw_png}",
                        base_url,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                clip_mp4 = tmp_dir / f"clip_{idx}.mp4"
                vf = (
                    f"crop=1920:1080:0:{y_offset},"
                    "drawbox=x=0:y=1010:w=1920:h=70:color=0x080d1a@0.88:t=fill,"
                    f"drawtext=text='{caption}':fontcolor=white:fontsize=28:x=(w-text_w)/2:y=1032"
                )
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-loop", "1",
                        "-i", str(raw_png),
                        "-t", "10",
                        "-vf", vf,
                        "-r", "30",
                        "-c:v", "libx264",
                        "-pix_fmt", "yuv420p",
                        str(clip_mp4),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                clip_paths.append(clip_mp4)

            concat_list = tmp_dir / "concat.txt"
            concat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in clip_paths) + "\n", encoding="utf-8")
            subprocess.run(
                [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(OUT_MP4)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(0.1)
            print(f"Recorded {OUT_MP4}")
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()
