#!/usr/bin/env python3
"""
07_upload_youtube.py — Upload videos to YouTube via Playwright browser automation

YouTube Data API quota (10,000 units/day) is exhausted quickly.
This script uses Playwright to control Chrome directly — no API quota needed.

Strategy:
  1. Open YouTube Studio upload dialog in real browser
  2. Inject the video file programmatically
  3. Fill title, description, set Public visibility
  4. Click Publish (Done button in wizard)
  5. Capture video ID from URL

Usage:
    python3 scripts/07_upload_youtube.py [--config config/config.json] [--ep 01]

Requires:
    pip install playwright browser-cookie3
    playwright install chromium
    Chrome must be logged into YouTube
"""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

try:
    import browser_cookie3
except ImportError:
    print("ERROR: pip install browser-cookie3 playwright")
    sys.exit(1)


STUDIO_URL = "https://studio.youtube.com"
UPLOAD_URL = "https://studio.youtube.com/channel/{channel_id}/videos/upload?d=ud"


def get_pw_cookies():
    cookies = []
    for domain in (".youtube.com", ".google.com"):
        try:
            for c in browser_cookie3.chrome(domain_name=domain):
                cookies.append({
                    "name": c.name, "value": c.value,
                    "domain": c.domain, "path": c.path,
                    "secure": bool(c.secure), "httpOnly": False,
                })
        except Exception:
            pass
    return cookies


async def upload_episode(page, video_path: Path, title: str, desc: str,
                          channel_id: str) -> str | None:
    """Upload one episode. Returns video ID or None."""
    url = UPLOAD_URL.format(channel_id=channel_id)
    print(f"  Navigating to upload page...")
    await page.goto(url, wait_until="domcontentloaded")
    await page.wait_for_timeout(4000)

    # Find file input (may be hidden)
    file_inputs = await page.locator("input[type='file']").all()
    if not file_inputs:
        print("  ERROR: No file input found")
        return None

    print(f"  Injecting file: {video_path.name}")
    await file_inputs[0].set_input_files(str(video_path))
    await page.wait_for_timeout(3000)

    # Fill title
    try:
        title_box = page.locator("#textbox").first
        await title_box.click(timeout=8000)
        await page.keyboard.press("Meta+a")
        await title_box.fill(title)
        print(f"  Title: {title[:60]}")
    except Exception as e:
        print(f"  Title error: {e}")

    await page.wait_for_timeout(500)

    # Fill description
    try:
        boxes = await page.locator("#textbox").all()
        if len(boxes) > 1:
            await boxes[1].click()
            await page.keyboard.press("Meta+a")
            await boxes[1].fill(desc)
            print("  Description filled")
    except Exception as e:
        print(f"  Desc error: {e}")

    # Audience: not for kids
    try:
        for label in ["No, it", "No, It", "不是专为儿童"]:
            rb = page.locator("tp-yt-paper-radio-button").filter(has_text=label).first
            if await rb.count() > 0:
                await rb.evaluate("el => el.click()")
                break
    except Exception:
        pass

    await page.wait_for_timeout(500)

    # Navigate through wizard steps
    for _ in range(5):
        nxt = page.locator('ytcp-button:has-text("下一步"), ytcp-button:has-text("Next")').first
        if await nxt.count() > 0:
            is_disabled = await nxt.evaluate("el => el.disabled || el.getAttribute('disabled') !== null")
            if not is_disabled:
                await nxt.evaluate("el => el.click()")
                await page.wait_for_timeout(2000)

        # Check if we reached visibility step
        pub = page.locator('tp-yt-paper-radio-button:has-text("公开"), tp-yt-paper-radio-button:has-text("Public")').first
        if await pub.count() > 0:
            await pub.evaluate("el => el.click()")
            print("  Visibility: Public ✓")
            await page.wait_for_timeout(500)
            break

    # Wait for upload to complete before publishing
    print("  Waiting for upload to complete...")
    for _ in range(60):  # max 5 minutes
        upload_done = await page.evaluate("""
            () => {
                const preview = document.querySelector('[preview-button]');
                if (preview) {
                    const txt = preview.textContent || '';
                    return !txt.includes('Uploading') && !txt.includes('上传中') && !txt.includes('%');
                }
                return true;
            }
        """)
        if upload_done:
            break
        await page.wait_for_timeout(5000)

    # Click Done/Publish
    for sel in ["#done-button", 'ytcp-button:has-text("发布")', 'ytcp-button:has-text("Publish")',
                'ytcp-button:has-text("Save")', "#save-button"]:
        btn = page.locator(sel).last
        if await btn.count() > 0:
            disabled = await btn.evaluate("el => el.disabled || el.getAttribute('disabled') !== null")
            if not disabled:
                await btn.evaluate("el => el.click()")
                print(f"  Published via [{sel}]")
                await page.wait_for_timeout(5000)
                break

    # Get video ID from URL or page
    vid_id = await page.evaluate("""
        () => {
            const url = window.location.href;
            const m = url.match(/\/video\/([A-Za-z0-9_-]{11})\//);
            if (m) return m[1];
            // Try from page content
            const links = document.querySelectorAll('a[href*="youtube.com/watch?v="]');
            for (const l of links) {
                const m2 = l.href.match(/v=([A-Za-z0-9_-]{11})/);
                if (m2) return m2[1];
            }
            return null;
        }
    """)
    return vid_id


async def main():
    from playwright.async_api import async_playwright

    parser = argparse.ArgumentParser(description="Upload to YouTube via Playwright")
    parser.add_argument("--config", default="config/config.json")
    parser.add_argument("--ep", help="Upload single episode (e.g. 01). Default: all.")
    parser.add_argument("--video-dir", default="./output")
    args = parser.parse_args()

    with open(args.config) as f:
        config = json.load(f)

    yt_cfg = config.get("upload", {}).get("youtube", {})
    if not yt_cfg.get("enabled", True):
        print("YouTube upload disabled in config.")
        return

    channel_id = yt_cfg.get("channel_id", "")
    if not channel_id:
        print("ERROR: Set upload.youtube.channel_id in config.json")
        sys.exit(1)

    pw_cookies = get_pw_cookies()
    video_dir = Path(args.video_dir)
    episodes = config.get("episodes", [])
    ep_map = {e["num"]: e for e in episodes}

    files = sorted(video_dir.glob("[0-9][0-9].burned.mp4"))
    if args.ep:
        files = [video_dir / f"{args.ep}.burned.mp4"]

    yt_ids_file = Path("yt_video_ids.json")
    yt_ids = json.loads(yt_ids_file.read_text()) if yt_ids_file.exists() else {}

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        ctx = await browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
        await ctx.add_cookies(pw_cookies)
        page = await ctx.new_page()

        # Check login
        await page.goto(STUDIO_URL, wait_until="domcontentloaded")
        await page.wait_for_timeout(3000)
        if "accounts.google.com" in page.url:
            print("ERROR: Not logged into YouTube in Chrome")
            await browser.close()
            sys.exit(1)
        print("YouTube Studio: logged in ✓")

        for video_path in files:
            if not video_path.exists():
                print(f"SKIP {video_path} (not found)")
                continue
            ep = video_path.stem.split(".")[0]
            ep_key = f"p{int(ep):02d}"

            if ep_key in yt_ids:
                print(f"SKIP {ep} (already uploaded: {yt_ids[ep_key]})")
                continue

            ep_info = ep_map.get(ep, {})
            subtitle = ep_info.get("subtitle", f"Episode {int(ep)}")
            series = config.get("project", {}).get("name", "Lecture")

            title = yt_cfg.get("title_template", "{series_name} {ep_num} — {subtitle}").format(
                series_name=series, ep_num=str(int(ep)), subtitle=subtitle
            )
            desc = f"{series} Episode {int(ep)}\n\nAI-assisted RAG-corrected subtitles."

            print(f"\nUploading {ep}: {title}")
            vid_id = await upload_episode(page, video_path, title, desc, channel_id)

            if vid_id:
                yt_ids[ep_key] = vid_id
                yt_ids_file.write_text(json.dumps(yt_ids, ensure_ascii=False, indent=2))
                print(f"  ✓ {ep} → https://www.youtube.com/watch?v={vid_id}")
            else:
                print(f"  ✗ Could not get video ID for {ep} — check Studio manually")

            await page.wait_for_timeout(3000)

        await browser.close()

    print(f"\nDone. IDs saved to {yt_ids_file}")


if __name__ == "__main__":
    asyncio.run(main())
