#!/usr/bin/env bash
# ============================================================
# 01_download.sh — Download lecture videos from Bilibili/YouTube
# ============================================================
# Usage: ./scripts/01_download.sh <url> [playlist_items]
# Example:
#   ./scripts/01_download.sh "https://www.bilibili.com/video/BVxxx"
#   ./scripts/01_download.sh "https://www.bilibili.com/video/BVxxx" "1-10"
# ============================================================
set -euo pipefail

URL="${1:?Usage: $0 <url> [playlist_items]}"
ITEMS="${2:-1-}"    # Default: all
OUTDIR="${OUTDIR:-./video}"

mkdir -p "$OUTDIR"

echo "Downloading from: $URL"
echo "Episodes: $ITEMS → $OUTDIR/"

yt-dlp \
  --cookies-from-browser chrome \
  -f "bv*[height<=720]+ba/b[height<=720]" \
  --merge-output-format mp4 \
  --yes-playlist \
  --playlist-items "$ITEMS" \
  -o "$OUTDIR/%(playlist_index)02d - %(title)s.%(ext)s" \
  "$URL"

echo "Done. Files in $OUTDIR/"
ls -lh "$OUTDIR/"
