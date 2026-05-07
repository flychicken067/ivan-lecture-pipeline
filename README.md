# Chinese Lecture Pipeline

A fully automated pipeline to download Chinese academic lecture videos, generate and RAG-correct subtitles using Claude AI, burn subtitles into video, and upload to Bilibili and YouTube.

Originally built for 吴展良教授《六祖坛经》 (19 lectures from NTU on the Platform Sutra). Generalized for any Chinese lecture series with a reference text corpus.

## What it does

```
Bilibili/YouTube
      ↓ yt-dlp
  Video files
      ↓ Whisper (mlx_whisper / openai-whisper)
  Raw subtitles (.srt)
      ↓ Word replacement + OpenCC (traditional→simplified)
  Corrected subtitles
      ↓ Claude API + RAG (reference text retrieval)
  RAG-corrected subtitles
      ↓ ffmpeg
  Burned video (.mp4)
      ↓
  Bilibili upload (chunked API)
  YouTube upload (Playwright, bypasses Data API quota)
  YouTube playlist (internal web API, no quota)
```

## Key innovations

### 1. Three-layer subtitle correction
ASR errors in academic Chinese (especially Classical Chinese, Buddhist terms, proper names) are corrected in three stages:
- **Layer 1**: Deterministic word replacement + Traditional→Simplified conversion (`03_correct_subs.py`)
- **Layer 2**: RAG + Claude API semantic correction using your reference text as context (`04_rag_correct.py`)

Cost: ~$0.25–$0.50 per hour of lecture (Claude Sonnet).

### 2. YouTube upload without Data API quota
YouTube Data API v3 allows only 6 uploads per day (10,000 unit quota). This pipeline uses Playwright to drive a real Chrome browser — no quota needed.

### 3. YouTube playlist via internal API
`youtubeinternal.com/youtubei/v1/browse/edit_playlist` with `SAPISIDHASH` authentication (computed from Chrome's live session cookies). Called from an in-browser `fetch()` so the auth is always fresh.

## Requirements

```bash
# Core
pip install yt-dlp browser-cookie3 opencc-python-reimplemented requests anthropic

# Playwright
pip install playwright
playwright install chromium

# Whisper (choose one):
pip install mlx-whisper     # Apple Silicon (fast)
pip install openai-whisper  # CPU (slower)

# ffmpeg
brew install ffmpeg  # macOS
```

## Setup

```bash
git clone https://github.com/yourusername/chinese-lecture-pipeline
cd chinese-lecture-pipeline

cp config/config_template.json config/config.json
# Edit config/config.json with your series info, API keys, episode list

# Add reference texts for RAG
mkdir -p config/texts
cp /path/to/your_reference_text.txt config/texts/

# Set Anthropic API key
export ANTHROPIC_API_KEY=sk-ant-...
```

## Usage

Run steps individually or chain them:

```bash
# Step 1: Download from Bilibili
./scripts/01_download.sh "https://www.bilibili.com/video/BVxxxxxxxxxx"

# Step 2: Transcribe (Whisper)
./scripts/02_transcribe.sh

# Step 3: Word correction + Traditional→Simplified
python3 scripts/03_correct_subs.py

# Step 4: RAG + Claude semantic correction
python3 scripts/04_rag_correct.py

# Step 5: Burn subtitles into video
./scripts/05_burn_subs.sh

# Step 6: Upload to Bilibili
python3 scripts/06_upload_bilibili.py

# Step 7: Upload to YouTube
python3 scripts/07_upload_youtube.py

# Step 8: Add to YouTube playlist
python3 scripts/08_youtube_playlist.py
```

Single episode only:
```bash
python3 scripts/03_correct_subs.py --ep 01
python3 scripts/04_rag_correct.py --ep 01
```

## config.json

Key fields:

| Field | Description |
|---|---|
| `subtitles.replacements` | Domain-specific word corrections (e.g. `"谈经": "坛经"`) |
| `subtitles.rag_reference_texts` | Paths to reference text files for RAG |
| `subtitles.rag_system_prompt` | Claude prompt template (use `{rag_context}`) |
| `subtitles.rag_model` | Claude model (default: `claude-sonnet-4-5`) |
| `upload.bilibili.tid` | Bilibili category ID (182 = 人文历史) |
| `upload.youtube.channel_id` | Your YouTube channel ID (UCxxxxxx) |
| `upload.youtube.playlist_id` | Target playlist ID (PLxxxxxx) |
| `episodes[].subtitle` | Per-episode subtitle for video titles |

## Directory structure

```
project/
├── video/          ← Downloaded source videos
├── subs/           ← Subtitle files (*.srt, *.corrected.srt, *.rag.srt)
├── output/         ← Burned videos (*.burned.mp4)
├── descriptions/   ← Upload results (bvid.txt, etc.)
├── config/
│   ├── config.json         ← Your config (gitignored)
│   ├── config_template.json
│   └── texts/              ← Reference texts for RAG
└── yt_video_ids.json       ← YouTube video IDs (auto-generated)
```

## YouTube quota workaround (deep dive)

YouTube Data API v3 costs 1,600 quota units per upload. At 10,000 units/day limit, that's 6 uploads/day. For 19 episodes, you'd need 4 days.

**This pipeline's solution**: Playwright controls a real Chrome window. YouTube Studio's upload page accepts file input injection and form filling via JavaScript. The browser's existing Google session handles authentication — no API key, no quota.

For playlist management, the YouTube web client uses `POST /youtubei/v1/browse/edit_playlist` internally. Authentication is a `SAPISIDHASH` computed as:
```
SAPISIDHASH {timestamp}_{sha1("{timestamp} {SAPISID} https://www.youtube.com")}
```
Calling this endpoint from within the browser (via `page.evaluate()`) ensures the session is always fresh.

## Cost estimate

For a 19-episode series (~70 min each):
- Whisper transcription: free (local)
- Claude API (RAG correction, sonnet-4-5): ~$3–5 total
- Everything else: free

## Notes

- Chrome must be open and logged into Bilibili/YouTube for cookie-based auth
- YouTube upload uses headless=False (visible window) so YouTube doesn't detect automation
- Bilibili upload uses the chunked upload API (same as the web client)
- The `STATUS_FAILED` response from the YouTube playlist API means the video is still transcoding — the pipeline polls until it succeeds

## License

MIT
