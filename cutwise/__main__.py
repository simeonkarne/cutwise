"""Command-line entry point for Cutwise."""

import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys

from . import remap, render_vtt


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _invalid_number(value):
    raise ValueError(f"invalid JSON number {value}")


def main():
    parser = argparse.ArgumentParser(
        prog="cutwise", description="Retime word-level transcripts for a sequence of cuts."
    )
    parser.add_argument("input", help="input JSON file, or - for stdin")
    parser.add_argument("--format", choices=["json", "vtt"], default="json")
    parser.add_argument("--max-words", type=int, help="words per WebVTT cue (default 6)")
    parser.add_argument("-o", "--output", help="write a new file instead of stdout")
    args = parser.parse_args()
    if args.max_words is not None and args.format != "vtt":
        parser.error("--max-words requires --format vtt")

    try:
        raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        document = json.loads(raw.decode("utf-8-sig"), parse_float=Decimal,
                              parse_constant=_invalid_number, object_pairs_hook=_object)
        timeline = remap(document)
        if args.format == "vtt":
            output = render_vtt(timeline, 6 if args.max_words is None else args.max_words)
        else:
            output = json.dumps(timeline, indent=2, ensure_ascii=False) + "\n"
        data = output.encode("utf-8")
        if args.output:
            with Path(args.output).open("xb") as stream:
                stream.write(data)
        else:
            sys.stdout.buffer.write(data)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
