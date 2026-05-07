#!/usr/bin/env bash
# ============================================================
# 02_transcribe.sh — Transcribe videos with Whisper (mlx_whisper on Apple Silicon)
# ============================================================
# Usage: ./scripts/02_transcribe.sh [video_dir]
# Requires: mlx_whisper (Apple Silicon) or whisper (CPU fallback)
# ============================================================
set -euo pipefail

VIDEO_DIR="${1:-./video}"
SUBS_DIR="${SUBS_DIR:-./subs}"
LANG="${LANG:-zh}"
MODEL="${MODEL:-mlx-community/whisper-large-v3-mlx}"
THRESHOLD="${THRESHOLD:-0.4}"

mkdir -p "$SUBS_DIR"

# Detect whisper backend
if command -v mlx_whisper &>/dev/null; then
  WHISPER_CMD="mlx_whisper"
  WHISPER_ARGS="--model $MODEL --language $LANG --condition-on-previous-text False --no-speech-threshold $THRESHOLD --output-format all"
  echo "Using mlx_whisper (Apple Silicon)"
elif command -v whisper &>/dev/null; then
  WHISPER_CMD="whisper"
  WHISPER_ARGS="--model large-v3 --language $LANG --no_speech_threshold $THRESHOLD --output_format all"
  echo "Using OpenAI Whisper (CPU)"
else
  echo "ERROR: Install mlx_whisper (pip install mlx-whisper) or whisper (pip install openai-whisper)"
  exit 1
fi

for f in "$VIDEO_DIR"/[0-9][0-9]\ -\ *.mp4; do
  base=$(basename "$f" .mp4)
  ep="${base:0:2}"
  srt="$SUBS_DIR/${ep}.srt"

  if [[ -f "$srt" ]]; then
    echo "SKIP $ep (already transcribed)"
    continue
  fi

  echo "Transcribing $ep..."

  # Extract 16kHz mono WAV (Whisper prefers this)
  tmp_wav="/tmp/whisper_${ep}.wav"
  ffmpeg -y -i "$f" -vn -ar 16000 -ac 1 -c:a pcm_s16le "$tmp_wav" \
    -loglevel error

  # Transcribe
  $WHISPER_CMD $WHISPER_ARGS --output-dir "$SUBS_DIR" "$tmp_wav"

  # Rename output to ep-based name
  mv "$SUBS_DIR/$(basename "$tmp_wav" .wav).srt" "$srt" 2>/dev/null || true
  rm -f "$tmp_wav"

  echo "  → $srt"
done

echo "Done. SRT files in $SUBS_DIR/"
