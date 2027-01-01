import contextlib
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app
import check
import get_models
from yeek.engine import MODES


class Startup(unittest.TestCase):
    def run_check(self, ready=True, answer="n", running=False, download=None):
        """Returns (exit code, printed text). ready is one answer, or a list with one for each look at a model."""
        looks = {"side_effect": ready} if isinstance(ready, list) else {"return_value": ready}
        with mock.patch.object(get_models, "ready", **looks), \
                mock.patch.object(get_models, "main", side_effect=download) as self.download, \
                mock.patch.object(app, "already_running", return_value=running), \
                mock.patch.object(app, "main") as self.started, \
                mock.patch("builtins.input", side_effect=[answer]) as self.asked, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            return check.main(), out.getvalue()

    def test_everything_here(self):
        code, text = self.run_check()
        self.assertEqual((code, text.count("OK")), (0, 6))
        self.asked.assert_not_called()
        self.started.assert_called_once_with(blocked=[])

    def test_the_lists_match_the_program(self):
        real = {path.relative_to(check.ROOT).as_posix() for path in (check.ROOT / "yeek").rglob("*")
                if path.is_file() and "__pycache__" not in path.parts}
        self.assertEqual(real, {name for name in check.FILES if name.startswith("yeek/")})
        self.assertEqual({mode.model: mode.label for mode in MODES.values()},
                         {name: label for name, (label, _) in check.MODELS.items()})
        self.assertEqual(set(check.MODELS), set(get_models.MODELS))

    def test_missing_program_file_stops_the_start(self):
        with mock.patch.object(check, "FILES", ["app.py", "yeek/gone.py"]):
            code, text = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("yeek/gone.py", text)
        self.started.assert_not_called()

    def test_missing_or_old_library_stops_the_start(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(check, "ROOT", Path(folder)):
            Path(folder, "requirements.txt").write_text("# note\n--extra-index-url https://x/?a==b\nnumpy==0.0.1\nnot-a-library==1\n")
            self.assertEqual(check.wrong_libraries(), ["numpy", "not-a-library"])
        with mock.patch.object(check, "wrong_libraries", return_value=["numpy"]):
            code, text = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("Setup.bat", text)
        self.started.assert_not_called()

    def test_missing_model_can_be_downloaded(self):
        code, text = self.run_check(ready=[True, True, True, False, True], answer=" Y ")
        self.assertEqual(code, 0)
        self.assertIn("until this is fixed: Hair & fur\n", text)
        self.assertIn("All models are ready", text)
        self.assertNotIn("Starting anyway", text)
        self.download.assert_called_once()

    def test_the_app_still_starts_without_a_model(self):
        for answer in ("n", "", EOFError):
            code, text = self.run_check(ready=[True, True, True, False, False], answer=answer)
            self.assertEqual(code, 0)
            self.assertIn("The other modes still work", text)
            self.download.assert_not_called()
            self.started.assert_called_once_with(blocked=["BiRefNet_HR-matting"])  # so a damaged one isn't used

    def test_failed_download_says_why(self):
        code, text = self.run_check(ready=[False] * 8, answer="y", download=SystemExit("No internet"))
        self.assertEqual(code, 0)
        self.assertIn("No internet", text)
        self.assertIn("no mode works", text)

    def test_nothing_is_checked_twice_when_already_open(self):
        with mock.patch.object(check, "check_models") as models, mock.patch.object(check, "wrong_libraries") as libraries:
            self.assertEqual(self.run_check(running=True)[0], 0)
        models.assert_not_called()
        libraries.assert_not_called()
        self.started.assert_called_once_with()


class Downloads(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        good = hashlib.sha256(b"good").hexdigest()
        for patch in (mock.patch.object(get_models, "ROOT", self.root), mock.patch.dict("os.environ"),
                      mock.patch.object(get_models, "MODELS", {"one": ("v1", {"a": good, "b": good, "c": good}), "two": ("v2", {"a": good})}),
                      mock.patch("huggingface_hub.snapshot_download", side_effect=self.fetch)):
            patch.start()
            self.addCleanup(patch.stop)
        self.calls, self.offline = [], ()
        (self.root / "models" / "one").mkdir(parents=True)
        (self.root / "models" / "one" / "a").write_bytes(b"good")
        (self.root / "models" / "one" / "b").write_bytes(b"bad")

    def fetch(self, name, revision, allow_patterns, local_dir, force_download):
        if name in self.offline:
            raise OSError("offline")
        self.calls.append((name, revision, allow_patterns, force_download))
        local_dir.mkdir(parents=True, exist_ok=True)
        for file in allow_patterns:
            (local_dir / file).write_bytes(b"good")

    def run_it(self):
        with contextlib.redirect_stdout(io.StringIO()):
            get_models.main()

    def test_only_bad_files_are_fetched_and_damaged_ones_are_forced(self):
        self.run_it()
        self.assertEqual(self.calls, [("ZhengPeng7/one", "v1", ["c"], False), ("ZhengPeng7/one", "v1", ["b"], True),
                                      ("ZhengPeng7/two", "v2", ["a"], False)])
        self.run_it()
        self.assertEqual(len(self.calls), 3)  # nothing left to do

    def test_one_failure_does_not_stop_the_others(self):
        self.offline = ("ZhengPeng7/one",)
        with self.assertRaisesRegex(SystemExit, "download one. Check your internet"):
            self.run_it()
        self.assertEqual([call[0] for call in self.calls], ["ZhengPeng7/two"])


if __name__ == "__main__":
    unittest.main()
