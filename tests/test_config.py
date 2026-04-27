from pathlib import Path
import tempfile
import textwrap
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

    def test_minimal_config_uses_real_string_defaults(self) -> None:
        # Regression: @dataclass(slots=True) replaces class attributes with
        # slot descriptors, so ClassName.field used to leak descriptor reprs
        # into AudioConfig.record_command / CommandsConfig.* on minimal configs.
        toml_body = textwrap.dedent(
            """
            [llm]
            default_profile = "fast"

            [llm.profiles.fast]
            repo = "google/gemma"
            model_file = "gemma.task"
            system_prompt = "Du bist Jarvis."
            """
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jarvis.toml"
            path.write_text(toml_body, encoding="utf-8")
            config = load_config(path)
        self.assertTrue(config.audio.record_command.startswith("arecord"))
        self.assertTrue(config.audio.playback_command.startswith("aplay"))
        self.assertIn("wyoming-openwakeword", config.commands.wakeword)
        self.assertIn("whisper-server", config.commands.asr)
        self.assertIn("wyoming_piper", config.commands.tts)
        self.assertIn("rhasspy3_http_api", config.commands.rhasspy)
