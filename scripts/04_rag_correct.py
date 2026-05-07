#!/usr/bin/env python3
"""
04_rag_correct.py — Layer 2: RAG + Claude API semantic correction

Reads *.corrected.srt, retrieves relevant chunks from reference texts,
uses Claude API to semantically correct each batch of subtitles,
outputs *.rag.srt.

Usage:
    python3 scripts/04_rag_correct.py [--config config/config.json] [--ep 01]

Requires:
    pip install anthropic
    export ANTHROPIC_API_KEY=sk-ant-...
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

try:
    import anthropic
except ImportError:
    print("ERROR: pip install anthropic")
    sys.exit(1)


# ── RAG helpers ──────────────────────────────────────────────────────────────

def load_reference_texts(paths: list[str], chunk_size: int = 500) -> list[dict]:
    """Load reference texts and split into chunks with keyword index."""
    chunks = []
    for path in paths:
        p = Path(path)
        if not p.exists():
            print(f"  Warning: reference text not found: {path}")
            continue
        text = p.read_text(encoding="utf-8")
        # Split into overlapping chunks
        for i in range(0, len(text), chunk_size // 2):
            chunk = text[i:i + chunk_size]
            if len(chunk) < 50:
                continue
            # Simple keyword index: all CJK words 2+ chars
            keywords = set(re.findall(r'[一-鿿]{2,4}', chunk))
            chunks.append({"text": chunk, "keywords": keywords, "source": p.name})
    print(f"  Loaded {len(chunks)} reference chunks from {len(paths)} texts")
    return chunks


def retrieve_context(query_text: str, chunks: list[dict], top_k: int = 3) -> str:
    """Simple keyword-overlap retrieval."""
    query_words = set(re.findall(r'[一-鿿]{2,4}', query_text))
    if not query_words:
        return ""
    scored = []
    for chunk in chunks:
        overlap = len(query_words & chunk["keywords"])
        if overlap > 0:
            scored.append((overlap, chunk["text"]))
    scored.sort(reverse=True)
    return "\n\n---\n\n".join(text for _, text in scored[:top_k])


# ── SRT helpers ──────────────────────────────────────────────────────────────

def parse_srt(content: str) -> list[dict]:
    """Parse SRT into list of {index, timestamp, lines}."""
    blocks = re.split(r'\n\n+', content.strip())
    entries = []
    for block in blocks:
        parts = block.split('\n', 2)
        if len(parts) < 3:
            continue
        entries.append({
            "index": parts[0],
            "timestamp": parts[1],
            "text": parts[2].strip(),
        })
    return entries


def entries_to_srt(entries: list[dict]) -> str:
    return '\n\n'.join(
        f"{e['index']}\n{e['timestamp']}\n{e['text']}"
        for e in entries
    ) + '\n'


# ── Correction ───────────────────────────────────────────────────────────────

def correct_batch(
    client: anthropic.Anthropic,
    entries: list[dict],
    context: str,
    system_prompt: str,
    model: str,
) -> list[str]:
    """Send a batch of subtitle lines to Claude for correction."""
    numbered = "\n".join(f"{i+1}. {e['text']}" for i, e in enumerate(entries))

    prompt = system_prompt.replace("{rag_context}", context or "（无参考原文）")
    prompt += f"\n\n请校对以下 {len(entries)} 条字幕，保持编号顺序输出，每条一行，不要解释：\n\n{numbered}"

    msg = client.messages.create(
        model=model,
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = msg.content[0].text.strip()

    # Parse numbered output
    corrected = []
    for line in raw.split('\n'):
        line = re.sub(r'^\d+\.\s*', '', line).strip()
        if line:
            corrected.append(line)

    # Fallback: if count mismatch, return originals
    if len(corrected) != len(entries):
        print(f"    Warning: got {len(corrected)} lines, expected {len(entries)}. Using originals.")
        return [e['text'] for e in entries]
    return corrected


def process_srt(
    input_path: Path,
    output_path: Path,
    ref_chunks: list[dict],
    config: dict,
):
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    sub_cfg = config.get("subtitles", {})
    batch_size = sub_cfg.get("rag_batch_size", 20)
    model = sub_cfg.get("rag_model", "claude-sonnet-4-5")
    system_prompt = sub_cfg.get("rag_system_prompt",
        "你是专业文字校对。\n参考原文：\n{rag_context}\n\n精校字幕，简体中文输出，行数不变，不解释。")

    entries = parse_srt(input_path.read_text(encoding="utf-8"))
    corrected_entries = []

    for i in range(0, len(entries), batch_size):
        batch = entries[i:i + batch_size]
        batch_text = " ".join(e["text"] for e in batch)
        context = retrieve_context(batch_text, ref_chunks) if ref_chunks else ""

        print(f"    Batch {i//batch_size + 1}/{(len(entries)-1)//batch_size + 1} ({len(batch)} lines)...")
        corrected_lines = correct_batch(client, batch, context, system_prompt, model)

        for entry, new_text in zip(batch, corrected_lines):
            corrected_entries.append({**entry, "text": new_text})

    output_path.write_text(entries_to_srt(corrected_entries), encoding="utf-8")
    print(f"  ✓ {input_path.name} → {output_path.name} ({len(corrected_entries)} lines)")


def main():
    parser = argparse.ArgumentParser(description="Layer 2: RAG + Claude semantic correction")
    parser.add_argument("--config", default="config/config.json")
    parser.add_argument("--ep", help="Process single episode (e.g. 01). Default: all.")
    parser.add_argument("--subs-dir", default="subs")
    args = parser.parse_args()

    if "ANTHROPIC_API_KEY" not in os.environ:
        print("ERROR: Set ANTHROPIC_API_KEY environment variable")
        sys.exit(1)

    config = load_config(args.config)
    sub_cfg = config.get("subtitles", {})
    ref_paths = sub_cfg.get("rag_reference_texts", [])
    chunk_size = sub_cfg.get("rag_chunk_size", 500)

    print("Loading reference texts for RAG...")
    ref_chunks = load_reference_texts(ref_paths, chunk_size)
    subs_dir = Path(args.subs_dir)

    if args.ep:
        files = [subs_dir / f"{args.ep}.corrected.srt"]
    else:
        files = sorted(subs_dir.glob("[0-9][0-9].corrected.srt"))

    if not files:
        print(f"No *.corrected.srt files in {subs_dir}/. Run 03_correct_subs.py first.")
        sys.exit(1)

    for srt_path in files:
        if not srt_path.exists():
            print(f"  SKIP {srt_path} (not found)")
            continue
        out_path = srt_path.with_name(srt_path.name.replace(".corrected.srt", ".rag.srt"))
        if out_path.exists():
            print(f"  SKIP {out_path.name} (already exists)")
            continue
        print(f"Processing {srt_path.name}...")
        process_srt(srt_path, out_path, ref_chunks, config)

    print("Done.")


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        return json.load(f)


if __name__ == "__main__":
    main()
