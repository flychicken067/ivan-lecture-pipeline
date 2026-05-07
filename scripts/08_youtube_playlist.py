#!/usr/bin/env python3
"""
08_youtube_playlist.py — Add uploaded videos to a YouTube playlist

Bypasses YouTube Data API quota by using YouTube's internal web client API
(the same endpoint the YouTube website uses), authenticated via in-browser fetch.

Two methods:
  1. In-browser fetch (PRIMARY): Open video page in Playwright, call API
     from the browser context — uses browser's own session cookies.
  2. Python requests (FALLBACK): Read cookies from Chrome directly.
     May fail if cookies have expired.

Usage:
    python3 scripts/08_youtube_playlist.py [--config config/config.json]

Requires:
    pip install playwright browser-cookie3
    Chrome must be logged into YouTube
"""

import argparse
import asyncio
import hashlib
import json
import ssl
import sys
import time
import urllib.request
from pathlib import Path

try:
    import browser_cookie3
except ImportError:
    print("ERROR: pip install browser-cookie3 playwright")
    sys.exit(1)

YT_API_KEY = "AIzaSyAO_FJ2SlqU8Q4STEHLGCilw_Y9_11qcW8"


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


async def add_to_playlist_browser(page, video_id: str, playlist_id: str) -> tuple[bool, str]:
    """Add video to playlist using in-browser fetch (uses live browser session)."""
    result = await page.evaluate(f"""
        async () => {{
            const cookies = document.cookie.split(';').reduce((acc, c) => {{
                const [k, v] = c.trim().split('=');
                acc[k] = v;
                return acc;
            }}, {{}});

            const sapisid = cookies['SAPISID'] || cookies['__Secure-3PAPISID'] || '';
            if (!sapisid) return {{error: 'no SAPISID'}};

            const ts = Math.floor(Date.now() / 1000);
            const msgBuffer = new TextEncoder().encode(ts + ' ' + sapisid + ' https://www.youtube.com');
            const hashBuffer = await crypto.subtle.digest('SHA-1', msgBuffer);
            const hashArray = Array.from(new Uint8Array(hashBuffer));
            const hashHex = hashArray.map(b => b.toString(16).padStart(2, '0')).join('');
            const auth = `SAPISIDHASH ${{ts}}_${{hashHex}}`;

            const resp = await fetch(
                'https://www.youtube.com/youtubei/v1/browse/edit_playlist?key={YT_API_KEY}&prettyPrint=false',
                {{
                    method: 'POST',
                    headers: {{
                        'Authorization': auth,
                        'Content-Type': 'application/json',
                        'X-Origin': 'https://www.youtube.com',
                        'X-Goog-AuthUser': '0',
                        'X-Youtube-Client-Name': '1',
                        'X-Youtube-Client-Version': '2.20250506.01.00',
                    }},
                    body: JSON.stringify({{
                        playlistId: '{playlist_id}',
                        actions: [{{addedVideoId: '{video_id}', action: 'ACTION_ADD_VIDEO'}}],
                        context: {{
                            client: {{clientName: 'WEB', clientVersion: '2.20250506.01.00'}},
                            user: {{lockedSafetyMode: false}},
                            request: {{useSsl: true}},
                        }},
                    }}),
                }}
            );
            const data = await resp.json();
            return {{httpStatus: resp.status, status: data.status, loggedIn: data.responseContext?.serviceTrackingParams?.find(s => s.service === 'GFEEDBACK')?.params?.find(p => p.key === 'logged_in')?.value}};
        }}
    """)

    if isinstance(result, dict) and result.get("error"):
        return False, result["error"]
    status = result.get("status", "?")
    logged_in = result.get("loggedIn", "?")
    if status == "STATUS_FAILED":
        return False, f"STATUS_FAILED (logged_in={logged_in})"
    if result.get("httpStatus") == 200 and status != "STATUS_FAILED":
        return True, f"STATUS_SUCCEEDED (logged_in={logged_in})"
    return False, f"unexpected: {result}"


async def main():
    from playwright.async_api import async_playwright

    parser = argparse.ArgumentParser(description="Add videos to YouTube playlist")
    parser.add_argument("--config", default="config/config.json")
    parser.add_argument("--ids-file", default="yt_video_ids.json")
    args = parser.parse_args()

    with open(args.config) as f:
        config = json.load(f)

    yt_cfg = config.get("upload", {}).get("youtube", {})
    playlist_id = yt_cfg.get("playlist_id", "")
    if not playlist_id:
        print("ERROR: Set upload.youtube.playlist_id in config.json")
        sys.exit(1)

    ids_file = Path(args.ids_file)
    if not ids_file.exists():
        print(f"ERROR: {ids_file} not found. Run 07_upload_youtube.py first.")
        sys.exit(1)

    video_ids = json.loads(ids_file.read_text())
    pw_cookies = get_pw_cookies()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
        await ctx.add_cookies(pw_cookies)
        page = await ctx.new_page()

        results = {}
        for ep_key, vid_id in sorted(video_ids.items()):
            print(f"Adding {ep_key} ({vid_id}) to playlist...")

            # Navigate to video page (required for in-browser fetch)
            await page.goto(f"https://www.youtube.com/watch?v={vid_id}",
                          wait_until="domcontentloaded")
            await page.wait_for_timeout(2000)

            ok, msg = await add_to_playlist_browser(page, vid_id, playlist_id)
            label = "✓" if ok else "✗"
            print(f"  {label} {ep_key}: {msg}")
            results[ep_key] = ok

        await browser.close()

    success = sum(1 for v in results.values() if v)
    total = len(results)
    print(f"\nDone: {success}/{total} added to playlist")
    print(f"Playlist: https://www.youtube.com/playlist?list={playlist_id}")


if __name__ == "__main__":
    asyncio.run(main())
