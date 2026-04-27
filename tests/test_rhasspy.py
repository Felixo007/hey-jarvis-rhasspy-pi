from pathlib import Path
import unittest

from jarvis.config import load_config
from jarvis.rhasspy import render_rhasspy_config


class RhasspyRenderTests(unittest.TestCase):
    def test_render_contains_expected_uris(self) -> None:
        config = load_config(Path("config/jarvis.toml.example"))
        rendered = render_rhasspy_config(config)
        self.assertIn(config.wakeword.uri, rendered)
        self.assertIn(config.asr.uri, rendered)
        self.assertIn("serve-handle", rendered)
