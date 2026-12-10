#!/usr/bin/env python3
"""Render edition_comparison.html into a crisp mobile-friendly 2x PNG via Playwright + Edge."""
import shutil
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from playwright.sync_api import sync_playwright

HTML_PATH = Path(r"d:\Agent\tftf-darabat\tools\standalone\edition_comparison.html")
OUT_PNG = Path(r"d:\Agent\tftf-darabat\build\百炼为战_离线进度版vs纪念版.png")
ARTIFACT_PNG = Path(r"C:\Users\lenovo\.gemini\antigravity\brain\f25467b3-8566-458c-9c2d-fcb74d88855b\edition_comparison_mobile.png")


def main():
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            headless=True,
        )
        page = browser.new_page(
            viewport={"width": 750, "height": 1200},
            device_scale_factor=2,
        )
        page.goto(HTML_PATH.resolve().as_uri(), wait_until="networkidle")
        poster = page.locator("#poster")
        box = poster.bounding_box()
        poster.screenshot(path=str(OUT_PNG))
        browser.close()

    shutil.copy2(OUT_PNG, ARTIFACT_PNG)
    print(f"Rendered PNG: {OUT_PNG} ({OUT_PNG.stat().st_size / 1024:.1f} KB), css_box={box['width']}x{box['height']} (@2x -> {int(box['width']*2)}x{int(box['height']*2)} px)")


if __name__ == "__main__":
    main()
