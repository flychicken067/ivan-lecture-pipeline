# Chinese Lecture Pipeline

A production pipeline for Chinese lecture series:

`download -> transcribe -> deterministic subtitle correction -> Claude RAG correction -> burn subtitles -> upload`

Originally built around 吴展良教授《六祖坛经》, then generalized for long-form Chinese lectures that need better subtitle quality and repeatable platform publishing.

## What this repo is good at

This repo is strong at four things:

- acquiring source videos from public platforms
- generating and correcting Chinese subtitles
- exporting burned-subtitle lecture videos
- distributing those videos to Bilibili and YouTube

It is especially useful when lecture content contains:

- classical Chinese
- Buddhist terminology
- proper nouns that generic ASR often gets wrong
- long multi-episode series that need consistent naming and correction rules

## What this repo does not automatically do

This is not a full course-packaging system by default.

Do not assume this repo already includes:

- chapter-card insertion
- quote-card insertion
- social promo image generation
- same-frame before/after visuals
- full episode compositing into a polished “course package”
- advanced long-listening audio mastering

Those can be added as a second packaging layer, but they are not the core scope of the current repo.

## Pipeline overview

```text
Bilibili / YouTube source
        ↓
01_download.sh
        ↓
02_transcribe.sh
        ↓
03_correct_subs.py
        ↓
04_rag_correct.py
        ↓
05_burn_subs.sh
        ↓
06_upload_bilibili.py
        ↓
07_upload_youtube.py
        ↓
08_youtube_playlist.py
```

## Core design

### 1. Subtitle quality is the real product layer

The repo treats subtitles as more than raw ASR output.

It uses a layered approach:

1. `Whisper transcription`
2. `Deterministic cleanup`
3. `Claude RAG correction with reference texts`

This is what makes the pipeline useful for academic or religious lectures where terminology matters.

### 2. YouTube upload is browser-first

This repo does not optimize around the YouTube Data API.

Instead, it uses Playwright with a real logged-in browser session so uploads are not blocked by daily API quota limits. That makes it practical for long series.

### 3. Playlist management uses the live browser session

Playlist edits work best when called from inside the browser context, using the same session YouTube already trusts.

That is more reliable than replaying exported cookies in a separate Python request flow.

## Requirements

```bash
# Core
pip install yt-dlp browser-cookie3 opencc-python-reimplemented requests anthropic

# Browser automation
pip install playwright
playwright install chromium

# Whisper (choose one)
pip install mlx-whisper
# or
pip install openai-whisper

# ffmpeg
brew install ffmpeg
```

## Setup

```bash
git clone https://github.com/flychicken067/ivan-lecture-pipeline.git
cd ivan-lecture-pipeline

cp config/config_template.json config/config.json
# edit config/config.json

mkdir -p config/texts
# put your reference texts here

export ANTHROPIC_API_KEY=sk-ant-...
```

## Script order

Use these scripts as the default execution path:

1. `scripts/01_download.sh`
2. `scripts/02_transcribe.sh`
3. `scripts/03_correct_subs.py`
4. `scripts/04_rag_correct.py`
5. `scripts/05_burn_subs.sh`
6. `scripts/06_upload_bilibili.py`
7. `scripts/07_upload_youtube.py`
8. `scripts/08_youtube_playlist.py`

If you already have local source videos, skip download.
If you already have acceptable subtitles, skip directly to the correction stages you still need.

## Typical usage

```bash
# 1. Download
./scripts/01_download.sh "https://www.bilibili.com/video/BVxxxxxxxxxx"

# 2. Transcribe
./scripts/02_transcribe.sh

# 3. Deterministic correction
python3 scripts/03_correct_subs.py

# 4. Claude RAG correction
python3 scripts/04_rag_correct.py

# 5. Burn subtitles
./scripts/05_burn_subs.sh

# 6. Upload to Bilibili
python3 scripts/06_upload_bilibili.py

# 7. Upload to YouTube
python3 scripts/07_upload_youtube.py

# 8. Add to playlist
python3 scripts/08_youtube_playlist.py
```

Single-episode runs:

```bash
python3 scripts/03_correct_subs.py --ep 01
python3 scripts/04_rag_correct.py --ep 01
```

## Config notes

Important fields in `config/config.json`:

| Field | Purpose |
|---|---|
| `subtitles.replacements` | stable domain-specific replacements |
| `subtitles.rag_reference_texts` | reference texts for retrieval |
| `subtitles.rag_system_prompt` | Claude correction prompt template |
| `subtitles.rag_model` | Claude model name |
| `upload.bilibili.tid` | Bilibili category ID |
| `upload.youtube.channel_id` | target YouTube channel |
| `upload.youtube.playlist_id` | target playlist |
| `episodes[].subtitle` | per-episode title suffix |

## Directory layout

```text
video/
subs/
output/
descriptions/
config/
yt_video_ids.json
```

## Known operational constraints

### YouTube Studio automation can drift

Selectors and workflow details in Studio can change.
When upload automation fails, inspect the real page state before assuming the browser session is still valid.

### `STATUS_FAILED` in playlist flow has two common causes

- the video is still transcoding
- the request is not really using the live logged-in browser session

### Burned subtitles are not the same as full course packaging

If you want a polished course product rather than a corrected lecture release, treat that as an additional packaging stage.

## Cost profile

For a long lecture series, the main paid step is Claude RAG correction.
In practice, that is usually still inexpensive relative to the amount of manual subtitle cleanup it replaces.

## License

MIT
