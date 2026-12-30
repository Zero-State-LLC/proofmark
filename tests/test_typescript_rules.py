from __future__ import annotations

import unittest
from pathlib import Path

from proofmark.analyzers.typescript import analyze_typescript_files

FIXTURES = Path(__file__).parent / "fixtures"


def findings_for(path: Path) -> tuple[set[str], list[str]]:
    findings, errors = analyze_typescript_files([(path.name, str(path.resolve()))])
    return {finding.rule_id for finding in findings}, errors


class TypeScriptRuleTests(unittest.TestCase):
    def test_bad_typescript_hits_core_rules(self) -> None:
        found, errors = findings_for(FIXTURES / "typescript" / "bad.ts")
        self.assertEqual(errors, [])
        for rule_id in ("PM001", "PM003", "PM004", "PM005", "PM006", "PM007", "PM008", "PM009", "PM010"):
            self.assertIn(rule_id, found, f"expected {rule_id} in {sorted(found)}")

    def test_good_typescript_is_clean(self) -> None:
        found, errors = findings_for(FIXTURES / "typescript" / "good.ts")
        self.assertEqual(errors, [])
        self.assertEqual(found, set())

    def test_javascript_flags_unvalidated_json(self) -> None:
        found, errors = findings_for(FIXTURES / "javascript" / "bad.js")
        self.assertEqual(errors, [])
        self.assertIn("PM006", found)


if __name__ == "__main__":
    unittest.main()
