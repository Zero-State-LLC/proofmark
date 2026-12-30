from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from proofmark.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


class CliTests(unittest.TestCase):
    def test_json_output_and_error_exit(self) -> None:
        from io import StringIO
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "bad.py"
            target.write_text((FIXTURES / "python" / "bad.py").read_text(encoding="utf-8"), encoding="utf-8")
            stdout = StringIO()
            with patch("sys.stdout", stdout):
                code = main(["--format", "json", str(target)])
            self.assertEqual(code, 1)
            payload = json.loads(stdout.getvalue())
            self.assertEqual(payload["tool"], "proofmark")
            self.assertGreater(payload["summary"]["error"], 0)
            self.assertIn("elapsed_ms", payload)

    def test_clean_file_exits_zero(self) -> None:
        from io import StringIO
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "good.py"
            target.write_text((FIXTURES / "python" / "good.py").read_text(encoding="utf-8"), encoding="utf-8")
            stdout = StringIO()
            with patch("sys.stdout", stdout):
                code = main([str(target)])
            self.assertEqual(code, 0)
            self.assertIn("Proofmark scanned", stdout.getvalue())

    def test_list_rules(self) -> None:
        from io import StringIO
        from unittest.mock import patch

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            code = main(["--list-rules"])
        self.assertEqual(code, 0)
        self.assertIn("PM001", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
