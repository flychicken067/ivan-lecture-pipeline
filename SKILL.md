---
name: chinese-lecture-pipeline
description: Use when automating Chinese academic lecture video production — downloading, transcribing with Whisper, RAG-correcting subtitles with Claude API using domain reference texts, burning subtitles, uploading to Bilibili, or uploading to YouTube when Data API quota is exhausted. Also use when managing YouTube playlists programmatically without the Data API.
---

# Chinese Lecture Pipeline

End-to-end automation for Chinese lecture video: download → transcribe → RAG-correct → burn → upload (Bilibili + YouTube).

## Pipeline Steps

| Step | Script | Key technique |
|------|--------|---------------|
| 1. Download | `01_download.sh` | yt-dlp + Chrome cookies |
| 2. Transcribe | `02_transcribe.sh` | mlx_whisper (Apple Silicon) or openai-whisper |
| 3. Word correction | `03_correct_subs.py` | JSON replacement dict + OpenCC t2s |
| 4. RAG correction | `04_rag_correct.py` | Claude API + TF-IDF keyword retrieval |
| 5. Burn subs | `05_burn_subs.sh` | ffmpeg subtitles filter, `-c copy` |
| 6. Upload Bilibili | `06_upload_bilibili.py` | Chunked upload API + browser cookies |
| 7. Upload YouTube | `07_upload_youtube.py` | Playwright (bypasses Data API quota) |
| 8. YouTube playlist | `08_youtube_playlist.py` | Internal API via in-browser fetch |

## Critical Patterns

### YouTube Upload (No Quota)
YouTube Data API: 1,600 units/upload, 10,000/day limit = 6 videos/day max.
Solution: Playwright drives real Chrome — no API key, no quota.

```python
# File injection into hidden input
file_inputs = await page.locator("input[type='file']").all()
await file_inputs[0].set_input_files(str(video_path))

# Studio wizard: Next → Next → Public → Done button (NOT publish-button)
btn = page.locator("#done-button").last
await btn.evaluate("el => el.click()")
```

### YouTube Playlist (Internal API)
YouTube's own web client API — no quota, no OAuth app approval needed.

**CRITICAL**: Call from inside the browser via `page.evaluate()`. Python `requests` uses expired cookies → `STATUS_FAILED`. Browser fetch uses live session → `STATUS_SUCCEEDED`.

```javascript
// In page.evaluate() — uses live browser session
const ts = Math.floor(Date.now() / 1000);
const msgBuffer = new TextEncoder().encode(ts + ' ' + sapisid + ' https://www.youtube.com');
const hashBuffer = await crypto.subtle.digest('SHA-1', msgBuffer);
const auth = `SAPISIDHASH ${ts}_${hexHash}`;

fetch('https://www.youtube.com/youtubei/v1/browse/edit_playlist?key=...', {
  method: 'POST',
  headers: { 'Authorization': auth, ... },
  body: JSON.stringify({ playlistId, actions: [{addedVideoId, action: 'ACTION_ADD_VIDEO'}], ... })
})
```

### STATUS_FAILED Diagnosis
`STATUS_FAILED` from playlist API can mean:
1. Video still transcoding (wait 5–60 min, then retry)
2. **Cookies expired in Python** — check `logged_in` field in response:
   - `logged_in: "1"` → wait for transcoding
   - `logged_in: "0"` → auth failed, use in-browser fetch instead

### RAG Subtitle Correction

```python
# Retrieve relevant chunks via keyword overlap
def retrieve_context(query_text, chunks, top_k=3):
    query_words = set(re.findall(r'[一-鿿]{2,4}', query_text))
    scored = [(len(query_words & c['keywords']), c['text']) for c in chunks]
    return '\n\n---\n\n'.join(text for _, text in sorted(scored, reverse=True)[:top_k])

# System prompt pattern
SYSTEM = """你是{domain}专业文字校对。
以下是参考原文：
{rag_context}

精校ASR字幕，重点：专有名词与原文对齐、术语统一。
输出简体中文，行数与输入完全相同，不解释。"""
```

## Common Issues

| Issue | Cause | Fix |
|-------|-------|-----|
| `STATUS_FAILED` after 1h | Expired Python cookies | Use `page.evaluate()` fetch instead |
| Studio "No file input" | Navigated to `/videos` not `/videos/upload?d=ud` | Use `?d=ud` URL |
| Save button disabled | No changes detected by Studio | Type title first, THEN click Save |
| Save button not found as `#save-button` | Wrong selector | Use `ytcp-button:has-text("Save")` |
| Bilibili `-799` rate limit | Too many API calls | Wait 5s between uploads |
| `triple_click()` AttributeError | Playwright Locator lacks this method | Use `Meta+a` then `fill()` |

## File Layout

```
project/
├── video/          ← Source videos (01 - title.mp4, ...)
├── subs/           ← *.srt → *.corrected.srt → *.rag.srt
├── output/         ← *.burned.mp4
├── config/
│   ├── config.json         ← Series config + replacements
│   └── texts/              ← Reference texts for RAG
└── yt_video_ids.json       ← {p01: videoId, ...}
```

## Cost

19 episodes × ~70 min = ~22 hours of lecture:
- Transcription: free (local Whisper)
- RAG correction: ~$3–5 (Claude Sonnet)
- Uploads: free

## Source

https://github.com/yourusername/chinese-lecture-pipeline
