from __future__ import annotations

import unittest
from pathlib import Path

from proofmark.analyzers.structural import analyze_structural
from proofmark.config import Config
from proofmark.engine import scan

FIXTURES = Path(__file__).parent / "fixtures"


class StructuralRuleTests(unittest.TestCase):
    def test_rust_flags_untyped_json_map(self) -> None:
        path = FIXTURES / "rust" / "bad.rs"
        found = {
            finding.rule_id
            for finding in analyze_structural(path.name, path.read_text(encoding="utf-8"), "rust")
        }
        self.assertIn("PM002", found)
        self.assertIn("PM003", found)
        self.assertIn("PM005", found)
        self.assertIn("PM006", found)

    def test_swift_flags_any_dictionary(self) -> None:
        path = FIXTURES / "swift" / "bad.swift"
        found = {
            finding.rule_id
            for finding in analyze_structural(path.name, path.read_text(encoding="utf-8"), "swift")
        }
        self.assertIn("PM002", found)
        self.assertIn("PM006", found)
        self.assertIn("PM005", found)

    def test_csharp_flags_dynamic(self) -> None:
        path = FIXTURES / "csharp" / "bad.cs"
        found = {
            finding.rule_id
            for finding in analyze_structural(path.name, path.read_text(encoding="utf-8"), "csharp")
        }
        self.assertIn("PM002", found)
        self.assertIn("PM003", found)
        self.assertIn("PM006", found)

    def test_kotlin_flags_any_map(self) -> None:
        path = FIXTURES / "kotlin" / "bad.kt"
        found = {
            finding.rule_id
            for finding in analyze_structural(path.name, path.read_text(encoding="utf-8"), "kotlin")
        }
        self.assertIn("PM002", found)
        self.assertIn("PM003", found)
        self.assertIn("PM006", found)
        self.assertIn("PM008", found)

    def test_gdscript_flags_dictionary_records(self) -> None:
        path = FIXTURES / "gdscript" / "bad.gd"
        found = {
            finding.rule_id
            for finding in analyze_structural(path.name, path.read_text(encoding="utf-8"), "gdscript")
        }
        self.assertIn("PM001", found)
        self.assertIn("PM004", found)
        self.assertIn("PM006", found)

    def test_c_is_marked_unsupported(self) -> None:
        root = FIXTURES / "c"
        result = scan([root], Config(root=root))
        self.assertIn("c", result.unsupported_files)
        self.assertEqual(result.findings, [])


if __name__ == "__main__":
    unittest.main()
