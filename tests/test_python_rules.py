from __future__ import annotations

import unittest
from pathlib import Path

from proofmark.analyzers.python import analyze_python

FIXTURES = Path(__file__).parent / "fixtures" / "python"


def rule_ids(path: Path) -> set[str]:
    source = path.read_text(encoding="utf-8")
    return {finding.rule_id for finding in analyze_python(path.name, source)}


class PythonRuleTests(unittest.TestCase):
    def test_bad_fixture_hits_core_rules(self) -> None:
        found = rule_ids(FIXTURES / "bad.py")
        for rule_id in ("PM001", "PM002", "PM003", "PM004", "PM005", "PM006", "PM007", "PM008", "PM009"):
            self.assertIn(rule_id, found, f"expected {rule_id} in {sorted(found)}")

    def test_good_fixture_is_clean(self) -> None:
        found = rule_ids(FIXTURES / "good.py")
        self.assertEqual(found, set())

    def test_typed_map_access_is_allowed(self) -> None:
        source = (
            "def count_names(counts: dict[str, int], key: str) -> int:\n"
            "    return counts.get(key, 0)\n"
        )
        found = {finding.rule_id for finding in analyze_python("maps.py", source)}
        self.assertNotIn("PM001", found)
        self.assertNotIn("PM002", found)

    def test_ignore_comment_suppresses_rule(self) -> None:
        source = (
            "def load(raw: str) -> str:\n"
            "    data = json.loads(raw)  # proofmark: ignore PM006\n"
            "    return raw\n"
        )
        found = {finding.rule_id for finding in analyze_python("ignore.py", source)}
        self.assertNotIn("PM006", found)


if __name__ == "__main__":
    unittest.main()
