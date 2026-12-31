from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from proofmark.config import load_config
from proofmark.engine import scan


class ConfigTests(unittest.TestCase):
    def test_rule_can_be_turned_off(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "proofmark.toml").write_text(
                "[rules]\nPM004 = \"off\"\nPM006 = \"off\"\n",
                encoding="utf-8",
            )
            (root / "sample.py").write_text(
                "def load(raw):\n    return raw\n",
                encoding="utf-8",
            )
            config = load_config(root)
            result = scan([root], config)
            rule_ids = {finding.rule_id for finding in result.findings}
            self.assertNotIn("PM004", rule_ids)

    def test_unknown_rule_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "proofmark.toml"
            path.write_text("[rules]\nPM999 = \"error\"\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(root, path)

    def test_documented_rules_apply_with_proofmark_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "proofmark.toml"
            path.write_text(
                "[proofmark]\ninclude = [\".\"]\n\n[rules]\nPM004 = \"warning\"\n",
                encoding="utf-8",
            )
            (root / "sample.py").write_text("def load(raw):\n    return raw\n", encoding="utf-8")
            config = load_config(root)
            self.assertEqual(config.severity_for("PM004"), "warning")
            result = scan([root], config)
            severities = [f.severity for f in result.findings if f.rule_id == "PM004"]
            self.assertTrue(severities)
            self.assertEqual(set(severities), {"warning"})

    def test_duplicate_rule_sections_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "proofmark.toml"
            path.write_text(
                "[proofmark.rules]\nPM004 = \"error\"\n\n[rules]\nPM004 = \"off\"\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_config(root, path)


if __name__ == "__main__":
    unittest.main()
