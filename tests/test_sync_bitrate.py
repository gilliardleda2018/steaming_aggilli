import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("sync_bitrate", ROOT / "integrations/nextcloud_azura/sync.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BitrateTests(unittest.TestCase):
    def setUp(self):
        self.mod = load()

    def size(self, kbps, seconds):
        return kbps * 1000 / 8 * seconds

    def test_short_tracks_keep_192(self):
        self.assertEqual(self.mod.choose_bitrate_kbps(5 * 60), 192)
        self.assertEqual(self.mod.choose_bitrate_kbps(None), 192)

    def test_80_minute_mix_fits_the_limit(self):
        # 80 min a 192 kbps = 115 MB (acima do limite); o novo cálculo escolhe 160 kbps.
        seconds = 80 * 60
        self.assertGreater(self.size(192, seconds), self.mod.UPLOAD_LIMIT_BYTES)
        kbps = self.mod.choose_bitrate_kbps(seconds)
        self.assertEqual(kbps, 160)
        self.assertLessEqual(self.size(kbps, seconds), self.mod.UPLOAD_LIMIT_BYTES)

    def test_two_hour_mix_fits_and_too_long_is_refused(self):
        kbps = self.mod.choose_bitrate_kbps(2 * 3600)
        self.assertLessEqual(self.size(kbps, 2 * 3600), self.mod.UPLOAD_LIMIT_BYTES)
        self.assertIsNone(self.mod.choose_bitrate_kbps(5 * 3600))

    def test_skip_is_recorded_by_etag(self):
        with tempfile.TemporaryDirectory() as directory:
            state_file = Path(directory) / "state.json"
            with patch.object(self.mod, "STATE_FILE", state_file):
                state = {}
                self.mod.record_skip(state, "long.m4a", '"e1"', "too long for upload limit")
            saved = json.loads(state_file.read_text())
            self.assertEqual(saved["long.m4a"], {"etag": '"e1"', "skipped": "too long for upload limit", "limit_mb": 100})

    def test_skip_is_retried_only_after_the_limit_grows(self):
        entry = {"etag": '"e1"', "skipped": "rejected by AzuraCast (413)", "limit_mb": 100}
        self.assertFalse(self.mod.should_retry_skip(entry))
        with patch.dict("os.environ", {"AGGILLI_UPLOAD_LIMIT_MB": "300"}):
            bigger = load()
        self.assertTrue(bigger.should_retry_skip(entry))

    def test_upload_limit_unchanged(self):
        self.assertEqual(self.mod.UPLOAD_LIMIT_BYTES, 100 * 1024**2)

    def test_upload_limit_can_match_azuracast(self):
        with patch.dict("os.environ", {"AGGILLI_UPLOAD_LIMIT_MB": "50"}):
            mod = load()
        self.assertEqual(mod.UPLOAD_LIMIT_BYTES, 50 * 1024**2)
        # 80 min com limite de 50 MiB: 80 kbps (~46 MiB).
        self.assertEqual(mod.choose_bitrate_kbps(80 * 60), 80)
        with patch.dict("os.environ", {"AGGILLI_UPLOAD_LIMIT_MB": "abc"}):
            with self.assertRaises(RuntimeError):
                load()

    def test_413_is_recorded_and_does_not_abort_the_run(self):
        source = (ROOT / "integrations/nextcloud_azura/sync.py").read_text(encoding="utf-8")
        block = source.split("if response.status_code == 413:", 1)[1].split("response.raise_for_status()", 1)[0]
        self.assertIn('record_skip(state, name, etag, "rejected by AzuraCast (413)")', block)
        self.assertIn("continue", block)


if __name__ == "__main__":
    unittest.main()
