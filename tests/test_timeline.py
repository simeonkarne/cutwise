import math
import random
import unittest
from decimal import Decimal

from cutwise import remap, render_vtt


def selection(start, end, src="a"):
    return {"src": src, "start_frame": start, "end_frame": end}


def word(text, start, end):
    return {"word": text, "start": start, "end": end}


def edit(words, cuts=None, fps=10):
    return {"fps": fps, "sources": {"a": words},
            "segments": [selection(0, 10)] if cuts is None else cuts}


class TimelineTests(unittest.TestCase):
    def test_midpoint_exactly_on_boundary_belongs_to_next_cut(self):
        result = remap(edit([word("border", 0.4, 0.6)],
                            [selection(0, 5), selection(5, 10)]))
        self.assertEqual(result["words"], [
            {"word": "border", "start_ms": 500, "end_ms": 600, "segment": 1}
        ])

    def test_clamps_both_ends_and_skips_removed_audio(self):
        result = remap(edit([word("cut", 0, 0.2), word("kept", 0.1, 0.9),
                             word("gone", 0.8, 1.1)], [selection(3, 7)]))
        self.assertEqual(result["words"], [
            {"word": "kept", "start_ms": 0, "end_ms": 400, "segment": 0}
        ])

    def test_reused_and_reordered_source_ids_do_not_collide(self):
        x, y = "one/same.wav", "two/same.wav"
        result = remap({"fps": 10,
                        "sources": {x: [word("A", 3.1, 3.3)], y: [word("B", 0, 1)]},
                        "segments": [selection(30, 36, x), selection(0, 10, y),
                                     selection(30, 36, x)]})
        self.assertEqual([w["word"] for w in result["words"]], ["A", "B", "A"])
        self.assertEqual([w["start_ms"] for w in result["words"]], [100, 600, 1700])
        self.assertEqual([s["record_frame"] for s in result["segments"]], [0, 6, 16])

    def test_fractional_rate_no_drift_across_30000_cuts(self):
        # Rounding each frame to 33 ms would lose 11 seconds here.
        result = remap(edit([], [selection(0, 1)] * 30000, "30000/1001"))
        self.assertEqual(result["duration_ms"], 1001000)
        self.assertEqual(result["duration_frames"], 30000)
        self.assertEqual(result["segments"][-1]["record_frame"], 29999)

    def test_snaps_half_frame_ties_forward_before_assigning_words(self):
        result = remap(edit([word("gone", 0.06, 0.08), word("kept", 0.1, 0.2)],
                            [{"src": "a", "start": Decimal("0.05"), "end": 0.15}]))
        self.assertEqual(result["segments"], [
            {"src": "a", "start_frame": 1, "end_frame": 2, "record_frame": 0}
        ])
        self.assertEqual(result["words"][0]["word"], "kept")
        self.assertEqual(len(result["words"]), 1)

    def test_short_word_never_overruns_end_of_cut(self):
        result = remap(edit([word("brief", 0.9997, 0.9999)]))
        self.assertEqual(result["words"][0]["start_ms"], 999)
        self.assertEqual(result["words"][0]["end_ms"], 1000)

    def test_overlapping_words_keep_start_order(self):
        result = remap(edit([word("second", 0.1, 0.2), word("first", 0, 0.9)]))
        self.assertEqual([w["word"] for w in result["words"]], ["first", "second"])
        self.assertIn("00:00:00.000 --> 00:00:00.900\nfirst second", render_vtt(result))

    def test_index_agrees_with_independent_scan_for_random_edits(self):
        rng = random.Random(31)
        # All timestamps here are integer milliseconds at 25 fps (40 ms per frame).
        source = [(i, i + rng.randrange(2, 40)) for i in range(0, 5000, 40)]
        entries = [word(str(a), a / 1000, b / 1000) for a, b in source]
        rng.shuffle(entries)
        cuts = [selection(i, i + rng.randint(1, 20)) for i in rng.choices(range(100), k=80)]
        result = remap(edit(entries, cuts, 25))
        expected = []
        offset = 0
        for j, cut in enumerate(cuts):
            left, right = cut["start_frame"] * 40, cut["end_frame"] * 40
            for a, b in source:
                if 2 * left <= a + b < 2 * right:
                    expected.append({"word": str(a), "segment": j,
                                     "start_ms": max(a, left) - left + offset,
                                     "end_ms": min(b, right) - left + offset})
            offset += right - left
        self.assertEqual(result["words"], expected)
        self.assertEqual(result["duration_ms"], offset)

    def test_invalid_inputs_fail_with_context(self):
        for value in (None, 0, True, 1001, "30/0", "29.97", 29.97):
            with self.subTest(fps=value), self.assertRaisesRegex(ValueError, "fps"):
                remap(edit([], fps=value))
        for cuts in ([], [selection(0, 0)], [selection(True, 1)], [selection(2, 1)],
                     [selection(0, 2, "unknown")], [dict(selection(1, 2), end=2)],
                     [{"src": "a", "start": 0, "end": 0.001}]):
            with self.subTest(cuts=cuts), self.assertRaisesRegex(ValueError, "segments"):
                remap(edit([], cuts))
        for bad in (word("", 0, 1), word("x", 1, 1), word("x", -1, 1),
                    word("x", False, 1), word("x", 1, math.inf), word("x", math.nan, 1)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "sources"):
                remap(edit([bad]))


class CaptionTests(unittest.TestCase):
    def test_cut_pause_and_length_each_start_a_new_cue(self):
        source = [word("one", 0, 0.1), word("two", 0.1, 0.2), word("three", 0.2, 0.3),
                  word("four", 0.8, 0.9), word("five", 1, 1.1)]
        text = render_vtt(remap(edit(source, [selection(0, 10), selection(10, 20)])),
                          max_words=2)
        self.assertEqual([b.splitlines()[-1] for b in text.strip().split("\n\n")],
                         ["WEBVTT", "one two", "three", "four", "five"])

    def test_text_escaping_and_unicode(self):
        result = remap(edit([word("café\n\n<hi> & -->", 0, 0.1)]))
        self.assertIn("café &lt;hi&gt; &amp; --&gt;", render_vtt(result))

    def test_hour_rollover(self):
        result = remap(edit([word("a", 3599.8, 3600.1)], [selection(0, 36002)]))
        self.assertIn("00:59:59.800 --> 01:00:00.100", render_vtt(result))

    def test_silent_timeline(self):
        self.assertEqual(render_vtt(remap(edit([]))), "WEBVTT\n\n")
