#!/usr/bin/env python3
"""
06_upload_bilibili.py — Upload burned videos to Bilibili via API

Uses Chrome cookies (no password needed). Reads config.json for titles,
descriptions, tags, cover images.

Usage:
    python3 scripts/06_upload_bilibili.py [--config config/config.json] [--ep 01]

Requires:
    pip install browser-cookie3 requests
    Chrome must be logged into Bilibili
"""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

try:
    import browser_cookie3
    import requests
except ImportError:
    print("ERROR: pip install browser-cookie3 requests")
    sys.exit(1)


# ── Bilibili Upload API ───────────────────────────────────────────────────────

PREUPLOAD_URL = "https://member.bilibili.com/preupload"
UPLOAD_URL    = "https://upos-sz-upcdnbda2.bilivideo.com"


def get_bili_session():
    """Build requests session with Chrome Bilibili cookies."""
    session = requests.Session()
    try:
        cj = browser_cookie3.chrome(domain_name=".bilibili.com")
        for c in cj:
            session.cookies.set(c.name, c.value, domain=c.domain, path=c.path)
    except Exception as e:
        print(f"Warning: Could not load Bilibili cookies: {e}")
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Referer": "https://member.bilibili.com/",
    })
    return session


def get_csrf(session) -> str:
    return session.cookies.get("bili_jct", "")


def preupload(session, filename: str, filesize: int) -> dict:
    """Get upload URL and upload_id."""
    resp = session.get(PREUPLOAD_URL, params={
        "zone": "cs",
        "upcdn": "bda2",
        "probe_version": "20221109",
        "name": filename,
        "r": "upos",
        "profile": "ugcupos/bup",
        "ssl": "0",
        "version": "2.14.0",
        "build": "2140000",
        "size": filesize,
        "webVersion": "2.14.0",
    })
    return resp.json()


def upload_file(session, video_path: Path) -> str | None:
    """Upload video file to Bilibili. Returns bvid on success."""
    filename = video_path.name
    filesize = video_path.stat().st_size

    print(f"  Preuploading {filename} ({filesize/1024/1024:.1f} MB)...")
    pre = preupload(session, filename, filesize)
    if pre.get("OK") != 1:
        print(f"  Preupload failed: {pre}")
        return None

    upload_id = pre["upload_id"]
    endpoint = f"https:{pre['endpoint']}"
    biz_id = pre["biz_id"]
    upos_uri = pre["upos_uri"].replace("upos://", "")

    # Chunked upload
    chunk_size = 10 * 1024 * 1024  # 10 MB chunks
    chunks = []
    with open(video_path, "rb") as f:
        part_num = 1
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            chunks.append((part_num, len(chunk), chunk))
            part_num += 1

    total_chunks = len(chunks)
    print(f"  Uploading {total_chunks} chunks...")

    # Get upload token
    resp = session.post(f"{endpoint}/{upos_uri}", params={
        "uploads": "",
        "output": "json",
        "profile": "ugcupos/bup",
        "filesize": filesize,
        "partsize": chunk_size,
        "biz_id": biz_id,
    })
    upload_info = resp.json()
    upload_token = upload_info.get("upload_id", upload_id)

    # Upload each chunk
    etags = []
    for part_num, chunk_len, chunk in chunks:
        print(f"    Chunk {part_num}/{total_chunks}...", end="\r")
        r = session.put(
            f"{endpoint}/{upos_uri}",
            params={
                "partNumber": part_num,
                "uploadId": upload_token,
                "chunk": part_num - 1,
                "chunks": total_chunks,
                "size": chunk_len,
                "start": (part_num - 1) * chunk_size,
                "end": (part_num - 1) * chunk_size + chunk_len,
                "total": filesize,
            },
            data=chunk,
            headers={"Content-Type": "application/octet-stream"},
        )
        if r.status_code not in (200, 206):
            print(f"\n  Upload chunk {part_num} failed: {r.status_code}")
            return None
        etags.append({"partNumber": part_num, "eTag": r.headers.get("ETag", "")})

    print(f"  All chunks uploaded.")

    # Complete upload
    r = session.post(f"{endpoint}/{upos_uri}", params={
        "output": "json",
        "name": filename,
        "profile": "ugcupos/bup",
        "uploadId": upload_token,
        "biz_id": biz_id,
    }, json={"parts": etags})

    return upos_uri, biz_id


def submit_video(session, csrf: str, upos_uri: str, biz_id: str,
                 title: str, desc: str, tid: int, tags: list, cover_url: str = "") -> dict:
    """Submit uploaded video for publishing."""
    resp = session.post(
        "https://member.bilibili.com/x/vu/web/add/v3",
        params={"csrf": csrf, "t": int(time.time())},
        headers={"Content-Type": "application/json"},
        json={
            "copyright": 1,
            "videos": [{
                "filename": upos_uri.split("/")[-1].split(".")[0],
                "title": title,
                "desc": "",
                "cid": biz_id,
            }],
            "source": "",
            "tid": tid,
            "cover": cover_url,
            "title": title,
            "tag": ",".join(tags),
            "desc_format_id": 0,
            "desc": desc,
            "recreate": -1,
            "dynamic": "",
            "subtitle": {"open": 0, "lan": ""},
        },
    )
    return resp.json()


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Upload to Bilibili")
    parser.add_argument("--config", default="config/config.json")
    parser.add_argument("--ep", help="Upload single episode (e.g. 01). Default: all.")
    parser.add_argument("--video-dir", default="./output")
    args = parser.parse_args()

    with open(args.config) as f:
        config = json.load(f)

    bili_cfg = config.get("upload", {}).get("bilibili", {})
    if not bili_cfg.get("enabled", True):
        print("Bilibili upload disabled in config.")
        return

    session = get_bili_session()
    csrf = get_csrf(session)
    if not csrf:
        print("ERROR: Not logged into Bilibili in Chrome. Open bilibili.com in Chrome first.")
        sys.exit(1)

    video_dir = Path(args.video_dir)
    episodes = config.get("episodes", [])
    ep_map = {e["num"]: e for e in episodes}

    files = sorted(video_dir.glob("[0-9][0-9].burned.mp4"))
    if args.ep:
        files = [video_dir / f"{args.ep}.burned.mp4"]

    bvid_dir = Path("descriptions")
    bvid_dir.mkdir(exist_ok=True)

    for video_path in files:
        ep = video_path.stem.split(".")[0]
        bvid_file = bvid_dir / f"{ep}_bvid.txt"
        if bvid_file.exists():
            print(f"SKIP {ep} (already uploaded: {bvid_file.read_text().strip()})")
            continue

        ep_info = ep_map.get(ep, {})
        subtitle = ep_info.get("subtitle", f"第{ep}集")
        series = config.get("project", {}).get("name", "讲座")

        title = bili_cfg.get("title_template", "{series_name}第{ep_num}集 — {subtitle}").format(
            series_name=series, ep_num=str(int(ep)), subtitle=subtitle
        )
        desc = bili_cfg.get("desc_template", "讲座系列。").format(
            series_name=series, ep_num=str(int(ep)), subtitle=subtitle,
            source_url=config.get("source", {}).get("url", "")
        )
        tags = bili_cfg.get("tags", [])
        tid = bili_cfg.get("tid", 182)

        print(f"Uploading {ep}: {title}")
        result = upload_file(session, video_path)
        if not result:
            print(f"  Upload failed for {ep}")
            continue

        upos_uri, biz_id = result
        print(f"  Submitting...")
        r = submit_video(session, csrf, upos_uri, biz_id, title, desc, tid, tags)

        if r.get("code") == 0:
            bvid = r["data"]["bvid"]
            url = f"https://www.bilibili.com/video/{bvid}"
            print(f"  ✓ {ep} → {bvid}")
            print(f"  URL: {url}")
            bvid_file.write_text(f"bvid={bvid}\nurl={url}\n")
        else:
            print(f"  ✗ Submit failed: {r}")

        time.sleep(5)  # Be polite

    print("Done.")


if __name__ == "__main__":
    main()
