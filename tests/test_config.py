from pathlib import Path
import unittest

from jarvis.config import load_config


class ConfigTests(unittest.TestCase):
    def test_load_example_config(self) -> None:
        config = load_config(Path("config/jarvis.toml.example"))
        self.assertEqual(config.wakeword.keyword_name, "hey_jarvis")
        self.assertEqual(config.llm.default_profile, "fast")
        self.assertIn("fast", config.llm.profiles)
        self.assertTrue(config.audio.beep_path.is_absolute())
        self.assertEqual(config.validate(), [])
