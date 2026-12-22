import logging
import tempfile
import unittest
from pathlib import Path

from server.debug_log import close_logging, setup_logging


class DebugLogTests(unittest.TestCase):
    def tearDown(self):
        close_logging()

    def test_debug_mode_writes_flushed_trace_and_redacts_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = setup_logging(debug=True, mode="test", log_dir=tmp)
            try:
                self.assertIsNotNone(log_path)
                self.assertTrue(Path(log_path).is_file())
                logger = logging.getLogger("server.test_trace")
                logger.debug("Trace event Authorization: Bearer super-secret-token")
                logger.debug("Header check api_key=my-hidden-key")
                content = Path(log_path).read_text(encoding="utf-8")
                self.assertIn("[DEBUG]", content)
                self.assertIn("server.test_trace", content)
                self.assertNotIn("super-secret-token", content)
                self.assertNotIn("my-hidden-key", content)
                self.assertIn("<redacted>", content)
            finally:
                close_logging()

    def test_non_debug_mode_creates_no_log_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = setup_logging(debug=False, mode="test", log_dir=tmp)
            try:
                self.assertIsNone(log_path)
                self.assertEqual(list(Path(tmp).iterdir()), [])
            finally:
                close_logging()
