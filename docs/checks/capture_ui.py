"""Capture desktop/mobile screenshots and a mobile check-in walkthrough video.

Requires a running server and a seeded database:
    EVT05_BASE=http://HOST:8000 python docs/checks/capture_ui.py
"""
import json
import os
import pathlib

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "evidence"
OUT.mkdir(parents=True, exist_ok=True)
manifest = json.loads((ROOT / "docs" / "checks" / "seed.json").read_text(encoding="utf-8"))
demo = manifest["demo"]
event = demo["event_code"]
token = demo["samples"][0]["token"]
base = (os.environ.get("EVT05_BASE") or "").rstrip("/")
if not base:
    raise SystemExit("请先设置 EVT05_BASE，例如 EVT05_BASE=http://活动系统主机:8000")


def shot(page, name):
    page.wait_for_timeout(700)
    page.screenshot(path=str(OUT / name), full_page=True)
    print("shot", name, page.viewport_size)


with sync_playwright() as p:
    browser = p.chromium.launch()
    desk = browser.new_context(viewport={"width": 1440, "height": 900})
    page = desk.new_page()
    for path, name in [
        ("/", "desktop-home.png"),
        ("/review", "desktop-review.png"),
        ("/checkin", "desktop-desk.png"),
        ("/roster", "desktop-roster.png"),
    ]:
        page.goto(base + path + "?event=" + event)
        page.wait_for_load_state("networkidle")
        shot(page, name)
    desk.close()

    phone = browser.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=2)
    pp = phone.new_page()
    for path, name in [
        ("/m/", "mobile-home.png"),
        ("/m/offline", "mobile-offline.png"),
        ("/m/onsite", "mobile-onsite.png"),
    ]:
        pp.goto(base + path + "?event=" + event)
        pp.wait_for_load_state("networkidle")
        shot(pp, name)
    pp.goto(base + "/p/" + token + "?event=" + event)
    pp.wait_for_load_state("networkidle")
    shot(pp, "mobile-credential.png")
    phone.close()

    video_dir = OUT / "video"
    video_dir.mkdir(exist_ok=True)
    vctx = browser.new_context(
        viewport={"width": 375, "height": 812},
        device_scale_factor=2,
        record_video_dir=str(video_dir),
        record_video_size={"width": 750, "height": 1624},
    )
    vp = vctx.new_page()
    vp.goto(base + "/m/checkin?event=" + event)
    vp.wait_for_load_state("networkidle")
    vp.fill("input[type=search]", demo["samples"][2]["name"])
    vp.click("text=查找")
    vp.wait_for_selector("text=签到", timeout=8000)
    vp.wait_for_timeout(800)
    vp.screenshot(path=str(OUT / "mobile-checkin-result.png"), full_page=True)
    vp.click("button:has-text('签到')")
    vp.wait_for_selector("text=进入下一环节", timeout=8000)
    vp.wait_for_timeout(900)
    vp.screenshot(path=str(OUT / "mobile-checkin-success.png"), full_page=True)
    vp.wait_for_timeout(600)
    vctx.close()
    video = sorted(video_dir.glob("*.webm"))[-1]
    print("video", video)
    browser.close()