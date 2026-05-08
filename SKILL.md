---
name: chinese-lecture-pipeline
description: Use when processing Chinese lecture series end-to-end: downloading source videos, transcribing with Whisper, deterministically correcting subtitles, RAG-correcting subtitles with Claude against reference texts, burning subtitles, uploading to Bilibili, uploading to YouTube through a logged-in browser session, or managing YouTube playlists without the Data API. Also use when the user wants a repeatable Chinese lecture video pipeline and needs clear decisions about subtitle quality, upload path, and platform constraints.
---

# Chinese Lecture Pipeline

End-to-end workflow for Chinese lecture series:

`download -> transcribe -> deterministic correction -> RAG correction -> burn -> upload`

Anchor to the scripts that actually exist in this repo. Do not imply full “course packaging” unless the repo is explicitly extended for chapter cards, quote cards, promo assets, or full episode compositing.

## When to use

Trigger this skill when the user asks to:

- download lecture videos from Bilibili or YouTube
- generate subtitles for long Chinese lectures
- correct ASR output with domain terminology
- use Claude plus reference texts to improve subtitle accuracy
- burn subtitles into lecture videos
- upload lecture videos to Bilibili
- upload lecture videos to YouTube
- add uploaded videos to a YouTube playlist
- build a reusable automation pipeline for Chinese lecture series

## Repo scripts

Use these files as the execution surface:

1. `scripts/01_download.sh`
2. `scripts/02_transcribe.sh`
3. `scripts/03_correct_subs.py`
4. `scripts/04_rag_correct.py`
5. `scripts/05_burn_subs.sh`
6. `scripts/06_upload_bilibili.py`
7. `scripts/07_upload_youtube.py`
8. `scripts/08_youtube_playlist.py`

## Recommended operating order

Run in this order unless the user explicitly wants only one stage:

1. Download
2. Transcribe
3. Deterministic subtitle correction
4. Claude RAG correction
5. Burn subtitles
6. Upload to Bilibili
7. Upload to YouTube
8. Add to YouTube playlist

Skip stages the user has already completed.

## Decision rules

### Subtitle strategy

Think in three layers:

1. `Raw Whisper transcript`
2. `Deterministic cleanup`
3. `Semantic correction with Claude + reference texts`

Use deterministic correction for:

- proper nouns
- recurring domain terms
- traditional-to-simplified normalization
- stable known replacements

Use Claude RAG correction for:

- dense academic terminology
- Buddhist or classical Chinese vocabulary
- places where reference texts exist and meaning drift matters

When using Claude, keep output structurally aligned with the original subtitle blocks if downstream scripts depend on that alignment.

### YouTube upload path

This repo is browser-first for YouTube uploads.

Prefer `scripts/07_upload_youtube.py` when:

- the user wants to avoid Data API quota
- Chrome is already logged into the target YouTube account
- a visible browser session is acceptable

Do not pretend this repo is an API-uploader-first tool. If the user specifically wants OAuth/API uploads, say that is a different upload path from this repo’s main design.

### Playlist path

Use the internal YouTube web API from inside the browser session.

Do not prefer Python `requests` plus exported cookies when `page.evaluate()` can use the live logged-in session.

## Critical constraints

### Stay honest about what this repo improves

This repo is strong at:

- video acquisition
- transcription
- subtitle correction
- subtitle burn-in
- Bilibili upload
- YouTube upload
- YouTube playlist automation

This repo does not, by itself, guarantee:

- chapter-card insertion
- quote-card insertion
- same-frame before/after visuals
- social promo asset generation
- full “course package” compositing
- advanced audio mastering beyond the existing scripts

Do not overclaim those capabilities unless they are added to the repo.

### Do not overstate visual upgrades

Burned subtitles do not automatically mean the lecture has become a polished course product.

If the user asks for “course-grade output”, be explicit whether the current repo produces:

- corrected subtitles
- a burned release
- or a true packaged course episode

### Browser automation realism

For YouTube Studio automation:

- expect UI drift
- validate the actual page before retrying selectors
- prefer visible browser runs over pretending the flow is perfectly stable

### Playlist failure diagnosis

If the playlist API returns `STATUS_FAILED`, separate two cases:

1. the video is still transcoding
2. auth is stale outside the browser session

Check whether the request is really using the live logged-in browser context before retrying blindly.

## Known good patterns

### RAG subtitle correction

Retrieve only short, relevant reference chunks before calling Claude.
Prefer focused context over dumping whole books.

Good prompt shape:

- role: domain proofreader
- context: retrieved passages
- task: fix terminology and semantic drift
- constraint: preserve structure, no explanations

### YouTube upload

Good browser pattern:

- open the direct upload route
- inject the file into the hidden file input
- fill metadata in order
- finish the wizard carefully

### Playlist mutation

Prefer in-browser `fetch()` with live session state over stale cookie replay outside the browser.

## File layout assumptions

The repo assumes a structure like:

```text
video/
subs/
output/
descriptions/
config/
yt_video_ids.json
```

Check `config/config_template.json` before assuming field names.

## Best-practice additions from production use

Use these operating principles while running the repo:

- treat subtitle quality as a product layer, not just ASR cleanup
- separate `transcript correctness` from `viewer readability`
- standardize titles and terminology across every episode in a series
- be precise about what changed in before/after comparisons
- never present different timestamps as if they were the same frame comparison

## If the user wants full course packaging

Say clearly that this repo currently provides the lecture-processing spine:

- acquisition
- subtitle quality
- burned export
- distribution

If the user also wants:

- chapter cards
- quote cards
- social promo images
- long-listening audio polish
- full course episode assembly

then that is a second packaging layer that should be added explicitly, not implied by this repo.
