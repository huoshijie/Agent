import contextlib
from email.parser import BytesParser
from email.policy import default
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import h3_runner as runner


class FakeClient:
    def __init__(self, failed=None, disconnected=None):
        self.failed = failed
        self.disconnected = disconnected
        self.submitted = []
        self.polls = {}

    def submit(self, case, image):
        name = case["name"]
        self.submitted.append(name)
        self.polls[name] = 0
        return {"id": name, "state": "queued"}

    def api(self, path):
        name = path.rsplit("/", 1)[1]
        if name == self.disconnected:
            raise ConnectionError("connection lost")
        self.polls[name] += 1
        if self.polls[name] == 1:
            return {"id": name, "state": "running", "step": 1, "steps": 4}
        return {"id": name, "state": "failed" if name == self.failed else "done", "seconds": 2, "error": "memory allocation failed" if name == self.failed else None}

    def download(self, name, path):
        path.write_bytes(b"mock output, not a real video")


class RunnerTests(unittest.TestCase):
    def test_duration_profile_is_fixed_resolution_and_valid_frames(self):
        cases = runner.load_profile("profiles/duration-tests.json")["cases"]
        self.assertEqual([c["frames"] for c in cases], [124, 192, 243, 345])
        self.assertTrue(all((c["width"], c["height"], c["steps"]) == (1344, 768, 4) for c in cases))

    def test_rejects_invalid_resolution_steps_frames_and_duplicate_names(self):
        base = {"name": "test", "width": 1344, "height": 768, "frames": 124, "steps": 4}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile.json"
            for changes in ({"width": 672}, {"steps": 20}, {"frames": 360}, {"frames": 500}, {"name": "../escape"}):
                with self.subTest(changes=changes):
                    path.write_text(json.dumps({"cases": [dict(base, **changes)]}))
                    with self.assertRaises(ValueError):
                        runner.load_profile(path)
            path.write_text(json.dumps({"cases": [base, base]}))
            with self.assertRaises(ValueError):
                runner.load_profile(path)

    def test_multipart_upload_contains_prompt_seed_image_and_patch(self):
        client = runner.Client(8833, "男童抬头\n<Picture 1>", 123)
        captured = {}
        def capture(path, data, content_type):
            captured.update(path=path, data=data, content_type=content_type)
            return {"id": "one", "state": "queued"}
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / "有 空格.png"
            image.write_bytes(b"\x89PNG test image")
            with patch.object(client, "api", side_effect=capture):
                client.submit(runner.load_profile("profiles/shot004.json")["cases"][0], image)
            header = ("Content-Type: " + captured["content_type"] + "\r\nMIME-Version: 1.0\r\n\r\n").encode()
            message = BytesParser(policy=default).parsebytes(header + captured["data"])
            fields = {part.get_param("name", header="content-disposition"): part.get_payload(decode=True) for part in message.iter_parts()}
            self.assertEqual(fields["seed"], b"123")
            self.assertEqual(fields["prompt"].decode(), "男童抬头\n<Picture 1>")
            self.assertEqual(fields["first-frame"], image.read_bytes())
            self.assertEqual(fields["patch"].decode(), runner.PATCH)
            self.assertEqual(captured["path"], "/v1/generations")

    def test_failed_generation_does_not_prevent_remaining_jobs(self):
        cases = runner.load_profile("profiles/duration-tests.json")["cases"]
        client = FakeClient(failed="T02_8s")
        with tempfile.TemporaryDirectory() as folder, patch("time.sleep"), contextlib.redirect_stdout(io.StringIO()):
            directory = Path(folder)
            rows = runner.run_comparison(client, directory / "image.png", directory, cases, 42, "prompt")
            self.assertEqual(len(client.submitted), 4)
            self.assertEqual(rows[1]["state"], "failed")
            self.assertEqual(rows[-1]["state"], "done")
            self.assertEqual(len(list(directory.glob("*.mp4"))), 3)
            self.assertIn("memory allocation failed", (directory / "compare.html").read_text())
            self.assertTrue((directory / "summary.csv").is_file())

    def test_connection_loss_stops_without_duplicate_submission(self):
        cases = runner.load_profile("profiles/duration-tests.json")["cases"]
        client = FakeClient(disconnected="T01_5s")
        with tempfile.TemporaryDirectory() as folder, patch("time.sleep"), contextlib.redirect_stdout(io.StringIO()):
            directory = Path(folder)
            with self.assertRaises(ConnectionError):
                runner.run_comparison(client, directory / "image.png", directory, cases, 42, "prompt")
            self.assertEqual(client.submitted, ["T01_5s"])
            rows = json.loads((directory / "results.json").read_text())
            self.assertEqual(rows[0]["state"], "client_error")


if __name__ == "__main__":
    unittest.main()
