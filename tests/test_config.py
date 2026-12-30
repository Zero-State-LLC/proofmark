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


if __name__ == "__main__":
    unittest.main()
