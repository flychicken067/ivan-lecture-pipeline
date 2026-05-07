#!/usr/bin/env python3
"""
03_correct_subs.py — Layer 1: Deterministic word correction + Traditional→Simplified

Reads *.srt from subs/, applies REPLACEMENTS from config.json,
converts traditional Chinese to simplified, outputs *.corrected.srt.

Usage:
    python3 scripts/03_correct_subs.py [--config config/config.json] [--ep 01]
"""

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import opencc
    HAS_OPENCC = True
except ImportError:
    HAS_OPENCC = False
    print("Warning: opencc not installed. Traditional→Simplified conversion disabled.")
    print("Install: pip install opencc-python-reimplemented")


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        return json.load(f)


def correct_text(text: str, replacements: dict, converter=None) -> str:
    """Apply word replacements then convert traditional→simplified."""
    for wrong, right in replacements.items():
        text = text.replace(wrong, right)
    if converter:
        text = converter.convert(text)
    return text


def process_srt(input_path: Path, output_path: Path, replacements: dict, converter=None):
    """Process a single SRT file."""
    content = input_path.read_text(encoding="utf-8")

    # Parse SRT: index, timestamp, text blocks
    blocks = re.split(r'\n\n+', content.strip())
    corrected_blocks = []

    for block in blocks:
        lines = block.split('\n')
        if len(lines) < 3:
            corrected_blocks.append(block)
            continue

        # lines[0] = index, lines[1] = timestamp, lines[2:] = text
        index = lines[0]
        timestamp = lines[1]
        text_lines = lines[2:]

        corrected_text = [correct_text(line, replacements, converter) for line in text_lines]
        corrected_blocks.append('\n'.join([index, timestamp] + corrected_text))

    output_path.write_text('\n\n'.join(corrected_blocks) + '\n', encoding="utf-8")
    print(f"  ✓ {input_path.name} → {output_path.name}")


def main():
    parser = argparse.ArgumentParser(description="Layer 1: Word correction + Traditional→Simplified")
    parser.add_argument("--config", default="config/config.json")
    parser.add_argument("--ep", help="Process single episode (e.g. 01). Default: all.")
    parser.add_argument("--subs-dir", default="subs")
    args = parser.parse_args()

    config = load_config(args.config)
    replacements = config.get("subtitles", {}).get("replacements", {})
    replacements.pop("_comment", None)
    subs_dir = Path(args.subs_dir)

    # Setup OpenCC converter
    converter = None
    if HAS_OPENCC:
        converter = opencc.OpenCC("t2s")  # Traditional → Simplified

    print(f"Replacements: {len(replacements)} rules")
    print(f"OpenCC: {'enabled' if converter else 'disabled'}")

    # Find SRT files to process
    if args.ep:
        files = [subs_dir / f"{args.ep}.srt"]
    else:
        files = sorted(subs_dir.glob("[0-9][0-9].srt"))

    if not files:
        print(f"No SRT files found in {subs_dir}/")
        sys.exit(1)

    for srt_path in files:
        if not srt_path.exists():
            print(f"  SKIP {srt_path} (not found)")
            continue
        out_path = srt_path.with_suffix("").with_name(srt_path.stem + ".corrected.srt")
        if out_path.exists():
            print(f"  SKIP {out_path.name} (already exists)")
            continue
        process_srt(srt_path, out_path, replacements, converter)

    print("Done.")


if __name__ == "__main__":
    main()
