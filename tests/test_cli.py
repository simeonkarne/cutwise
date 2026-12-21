import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEMO = "examples/demo.json"


def run_cli(*args, stdin=""):
    return subprocess.run([sys.executable, "-m", "cutwise", *args], cwd=ROOT,
                          input=stdin, encoding="utf-8", capture_output=True, timeout=10)


class CommandTests(unittest.TestCase):
    def test_demo_json(self):
        proc = run_cli(DEMO)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        output = json.loads(proc.stdout)
        self.assertEqual((output["duration_frames"], output["duration_ms"]), (90, 3003))
        self.assertEqual(len(output["words"]), 7)
        self.assertNotIn("Discarded", proc.stdout)

    def test_stdin_to_vtt(self):
        proc = run_cli("-", "--format", "vtt", stdin=(ROOT / DEMO).read_text("utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "WEBVTT\n\n"
                         "00:00:00.147 --> 00:00:00.697\nReady?\n\n"
                         "00:00:01.031 --> 00:00:01.701\nLet's go!\n\n"
                         "00:00:02.152 --> 00:00:03.003\nFirst, open the box.\n\n")

    def test_output_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "output.vtt"
            result = run_cli(DEMO, "--format", "vtt", "--max-words", "1", "-o", str(path))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "")
            payload = path.read_bytes()
            self.assertEqual(payload.count(b" --> "), 7)
            self.assertEqual(run_cli(DEMO, "-o", str(path)).returncode, 2)
            self.assertEqual(path.read_bytes(), payload)

    def test_invalid_input_is_never_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.json"
            for raw in ('{"fps": 25, "fps": 30}', '{"fps": NaN}', '[', '{}'):
                with self.subTest(raw=raw):
                    result = run_cli("-", "-o", str(path), stdin=raw)
                    self.assertEqual(result.returncode, 2)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertFalse(path.exists())

    def test_bad_max_words(self):
        for args in (("--max-words", "1"), ("--format", "vtt", "--max-words", "0")):
            result = run_cli(DEMO, *args)
            self.assertEqual(result.returncode, 2)
            self.assertIn("error:", result.stderr)
