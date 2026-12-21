"""Group remapped words into WebVTT cues without crossing cuts."""

from html import escape


def _time(ms: int) -> str:
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def render_vtt(timeline: dict, max_words: int = 6) -> str:
    """Break on cuts, pauses of at least half a second, and the word limit."""
    if type(max_words) is not int or max_words < 1:
        raise ValueError("max_words must be a positive integer")
    lines = ["WEBVTT", ""]
    group = []
    start = end = 0
    segment = None

    def flush():
        lines.extend([f"{_time(start)} --> {_time(end)}",
                      escape(" ".join(group), quote=False), ""])

    for word in timeline["words"]:
        if group and (word["segment"] != segment or len(group) >= max_words
                      or word["start_ms"] - end >= 500):
            flush()
            group.clear()
        if not group:
            segment = word["segment"]
            start = end = word["start_ms"]
        group.append(word["word"])
        end = max(end, word["end_ms"])
    if group:
        flush()
    return "\n".join(lines) + "\n"
