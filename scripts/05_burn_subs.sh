#!/usr/bin/env bash
# ============================================================
# 05_burn_subs.sh — Burn subtitles into video with ffmpeg
# ============================================================
# Usage: ./scripts/05_burn_subs.sh [video_dir] [subs_dir] [output_dir]
# ============================================================
set -euo pipefail

VIDEO_DIR="${1:-./video}"
SUBS_DIR="${2:-./subs}"
OUT_DIR="${3:-./output}"
FONT="${FONT:-PingFang SC}"
FONT_SIZE="${FONT_SIZE:-22}"
MARGIN_V="${MARGIN_V:-40}"

# Use ffmpeg-full if available (better codec support)
FFMPEG="ffmpeg"
if command -v /opt/homebrew/opt/ffmpeg-full/bin/ffmpeg &>/dev/null; then
  FFMPEG="/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"
fi

mkdir -p "$OUT_DIR"

for f in "$VIDEO_DIR"/[0-9][0-9]\ -\ *.mp4; do
  base=$(basename "$f" .mp4)
  ep="${base:0:2}"
  srt="$SUBS_DIR/${ep}.rag.srt"

  # Fallback to corrected or raw srt
  [[ -f "$srt" ]] || srt="$SUBS_DIR/${ep}.corrected.srt"
  [[ -f "$srt" ]] || srt="$SUBS_DIR/${ep}.srt"

  if [[ ! -f "$srt" ]]; then
    echo "SKIP $ep (no subtitle file found)"
    continue
  fi

  out="$OUT_DIR/${ep}.burned.mp4"
  if [[ -f "$out" ]]; then
    echo "SKIP $ep (already burned)"
    continue
  fi

  echo "Burning $ep ($srt)..."
  "$FFMPEG" -y -i "$f" \
    -vf "subtitles='${srt}':force_style='FontName=${FONT},FontSize=${FONT_SIZE},Outline=1,MarginV=${MARGIN_V}'" \
    -c:v libx264 -preset fast -crf 23 -c:a copy \
    "$out" -loglevel error -stats

  echo "  → $out"
done

echo "Done. Videos in $OUT_DIR/"
