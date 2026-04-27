from pathlib import Path
import unittest

from jarvis.checks import run_checks
from jarvis.config import load_config


class CheckTests(unittest.TestCase):
    def test_checks_report_config_is_valid(self) -> None:
        config = load_config(Path("config/jarvis.toml.example"))
        report = run_checks(config)
        self.assertTrue(report.ok)
        self.assertIsInstance(report.warnings, list)
