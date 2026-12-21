"""Exact frame arithmetic and indexed lookup for hard-cut edits."""

from bisect import bisect_left
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
import re
from typing import Any, Dict, List


def _nearest(value: Fraction) -> int:
    """Round a nonnegative rational number, with half ties going forward."""
    return (2 * value.numerator + value.denominator) // (2 * value.denominator)


def _rate(value: Any) -> Fraction:
    if type(value) is int:
        rate = Fraction(value)
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+(?:/[1-9][0-9]*)?", value):
        rate = Fraction(value)
    else:
        raise ValueError('fps must be an integer or a ratio such as "30000/1001"')
    if not 1 <= rate <= 1000:
        raise ValueError("fps must be between 1 and 1000")
    return rate


def _seconds(value: Any, label: str) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f"{label} must be a number of seconds")
    decimal = Decimal(str(value))
    if not decimal.is_finite() or decimal < 0:
        raise ValueError(f"{label} must be finite and nonnegative")
    # Bound decimal expansion before constructing a potentially huge fraction.
    if abs(decimal.as_tuple().exponent) > 30:
        raise ValueError(f"{label} has an unsupported decimal exponent")
    return Fraction(decimal)


def _frame(value: Any, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


@dataclass(frozen=True)
class _Word:
    text: str
    start: Fraction
    end: Fraction

    @property
    def midpoint(self) -> Fraction:
        return (self.start + self.end) / 2


class _Index:
    def __init__(self, name: str, entries: Any):
        label = f"sources[{name!r}]"
        if not isinstance(entries, list):
            raise ValueError(f"{label} must be an array of words")
        words = []
        for i, item in enumerate(entries):
            ref = f"{label}[{i}]"
            if not isinstance(item, dict) or not isinstance(item.get("word"), str):
                raise ValueError(f"{ref}.word must be a string")
            text = " ".join(item["word"].split())
            if not text or "\x00" in text:
                raise ValueError(f"{ref}.word must contain text without NUL characters")
            start = _seconds(item.get("start"), f"{ref}.start")
            end = _seconds(item.get("end"), f"{ref}.end")
            if end <= start:
                raise ValueError(f"{ref} must have positive duration")
            words.append(_Word(text, start, end))
        self.words = sorted(words, key=lambda w: w.midpoint)
        self.midpoints = [w.midpoint for w in self.words]

    def select(self, start: Fraction, end: Fraction) -> List[_Word]:
        """Use [start, end) so a midpoint on a shared boundary occurs once."""
        lo = bisect_left(self.midpoints, start)
        hi = bisect_left(self.midpoints, end)
        # Nested speech intervals can have a different start and midpoint order.
        return sorted(self.words[lo:hi], key=lambda w: w.start)


def _bounds(segment: dict, rate: Fraction, label: str):
    frames = "start_frame" in segment or "end_frame" in segment
    seconds = "start" in segment or "end" in segment
    if frames == seconds:
        raise ValueError(f"{label} needs either start/end or start_frame/end_frame")
    if frames:
        first = _frame(segment.get("start_frame"), f"{label}.start_frame")
        last = _frame(segment.get("end_frame"), f"{label}.end_frame")
    else:
        first = _nearest(_seconds(segment.get("start"), f"{label}.start") * rate)
        last = _nearest(_seconds(segment.get("end"), f"{label}.end") * rate)
    if last <= first:
        raise ValueError(f"{label} must span at least one frame after snapping")
    return first, last


def remap(document: Dict[str, Any]) -> Dict[str, Any]:
    """Build a JSON-ready record of cuts and transcript words in playback order."""
    if not isinstance(document, dict):
        raise ValueError("input must be a JSON object")
    rate = _rate(document.get("fps"))
    sources = document.get("sources")
    segments = document.get("segments")
    if not isinstance(sources, dict) or not sources:
        raise ValueError("sources must be a nonempty object")
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments must be a nonempty array")
    indexes = {}
    for name, entries in sources.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("each source needs a nonempty string ID")
        indexes[name] = _Index(name, entries)

    record_frame = 0
    cuts, words = [], []
    for i, segment in enumerate(segments):
        label = f"segments[{i}]"
        if not isinstance(segment, dict):
            raise ValueError(f"{label} must be an object")
        name = segment.get("src")
        if not isinstance(name, str) or name not in indexes:
            raise ValueError(f"{label}.src must name a known source")
        first, last = _bounds(segment, rate, label)
        cuts.append({"src": name, "start_frame": first, "end_frame": last,
                     "record_frame": record_frame})
        source_in, source_out = first / rate, last / rate
        offset = (record_frame - first) / rate
        record_frame += last - first
        cut_end_ms = _nearest(1000 * record_frame / rate)

        for w in indexes[name].select(source_in, source_out):
            start = _nearest(1000 * (max(source_in, w.start) + offset))
            end = _nearest(1000 * (min(source_out, w.end) + offset))
            # Even a sub-millisecond word must fit inside its cut in WebVTT.
            start = min(start, cut_end_ms - 1)
            words.append({"word": w.text, "segment": i, "start_ms": start,
                          "end_ms": max(start + 1, end)})

    return {"fps": str(rate), "duration_frames": record_frame,
            "duration_ms": _nearest(1000 * record_frame / rate),
            "segments": cuts, "words": words}
