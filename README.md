# Cutwise

**Keep captions in sync after a hard cut.** Cutwise takes word timestamps from the original recordings and a list of edits, then writes WebVTT captions or a JSON timeline for the new sequence. You can rearrange takes, repeat a line, or cut a pause without running speech recognition again.

This standalone adaptation of a video editing workflow runs offline with Python 3.9+ and the standard library. It reads timing data only. The example is synthetic.

## Try it

From the repository root, run these commands.

```sh
python3 -m cutwise examples/demo.json --format vtt
python3 -m cutwise examples/demo.json
python3 -m unittest discover -v
```

In the [sample edit](examples/demo.json), a question recorded three seconds into the first take moves to the opening. A second take supplies the reply. A final cut returns to the beginning of the first take.

| Source | Original frame range | Output frame range | Caption |
| --- | ---: | ---: | --- |
| narration | [90, 120) | [0, 30) | Ready? |
| reply | [0, 30) | [30, 60) | Let's go! |
| narration | [0, 30) | [60, 90) | First, open the box. |

At 30000/1001 frames per second, these 90 frames last exactly 3.003 seconds. The first command prints the following captions.

```vtt
WEBVTT

00:00:00.147 --> 00:00:00.697
Ready?

00:00:01.031 --> 00:00:01.701
Let's go!

00:00:02.152 --> 00:00:03.003
First, open the box.
```

## Input and output

Use `-` to read JSON from standard input. With `-o`, Cutwise creates a new UTF-8 file and refuses to overwrite an existing file. The default output is JSON on standard output.

```sh
python3 -m cutwise examples/demo.json -o timeline.json
python3 -m cutwise - --format vtt --max-words 4 -o captions.vtt < examples/demo.json
```

A minimal edit looks like this.

```json
{
  "fps": 25,
  "sources": {
    "take": [{"word": "Hello", "start": 2.1, "end": 2.5}]
  },
  "segments": [
    {"src": "take", "start_frame": 50, "end_frame": 75}
  ]
}
```

The word starts at 100 ms on the edited timeline. Each source ID is an opaque string. Cutwise never opens a file named by an ID.

- **Frame rate** accepts whole numbers or exact ratios such as `"24000/1001"`, from 1 to 1000 fps. Use the timeline's actual rate.
- **Words** have a nonempty `word` string and nonnegative numeric `start` and `end` times in seconds, with `end > start`. A source can be silent. Input order within a source is flexible.
- **Segments** appear in playback order. Specify either integer `start_frame` and `end_frame` or numeric `start` and `end` in seconds. Both boundaries snap to the nearest frame, moving half-frame ties forward. A cut must retain at least one frame. Ranges include the start and exclude the end.
- **JSON output** includes `fps` as a reduced ratio string, `duration_frames`, `duration_ms`, the normalized `segments` with zero-based `record_frame` positions, and `words` with millisecond boundaries and a zero-based `segment` index.
- **WebVTT output** breaks cues at each cut, after pauses of at least 500 ms, and after six tokens by default. `--max-words` changes the token limit. Text is escaped and internal whitespace is normalized.

## Timing model

1. Group words by source and sort them by midpoint. For each cut, use two binary searches to select midpoints in the half-open source interval. A word straddling a shared boundary appears once, on the side containing its midpoint. Repeating a source interval intentionally repeats its words.
2. Clip each selected word to the source interval. Shift it by the difference between the cut's output frame and its first source frame, divided by the frame rate.
3. Advance an integer frame counter by the length of the cut. Keep times as exact fractions until rounding each absolute output timestamp to milliseconds. A token shorter than a millisecond receives at least 1 ms within the cut.

Why keep the frame counter? Rounding every 30000/1001 fps frame to 33 ms before adding them would lose **11 seconds over 30,000 frames**. The [drift test](tests/test_timeline.py) verifies an exact duration of 1,001,000 ms across 30,000 one-frame edits.

For a source with *n* words, indexing takes O(n log n) time and O(n) space. Selecting a cut takes O(log n + k) for *k* matches. Sorting those matches by start time for overlapping speech costs up to O(k log k). Cutwise holds the input and output in memory.

## Limits and verification

The model assumes one constant frame rate, hard cuts, and normal playback speed. Convert variable-frame-rate timestamps to a consistent editor timebase first. Transitions, speed changes, forced alignment, and speaker separation are outside the model. Overlapping speech can produce overlapping cues. Extremely short adjacent words may share a millisecond.

The [tests](tests/) compare indexed results with a simple linear scan over 80 seeded random edits, check repeated and reordered sources, exercise exact boundary ties, and run the CLI through files and pipes. Invalid input exits with status 2 and a diagnostic on standard error.
