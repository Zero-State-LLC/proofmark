from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from proofmark.models import Finding, Severity

ANALYZER = Path(__file__).resolve().parent.parent / "ts" / "analyze.mjs"


@dataclass
class AnalyzerFinding:
    rule_id: str
    severity: Severity
    path: str
    line: int
    column: int
    message: str
    hint: str
    language: str


def analyze_typescript_files(
    files: list[tuple[str, str]],
) -> tuple[list[Finding], list[str]]:
    if not files:
        return [], []
    node = shutil.which("node")
    if node is None:
        return [], [
            "TypeScript and JavaScript analysis needs Node.js on PATH."
        ]
    if not ANALYZER.is_file():
        return [], [f"missing TypeScript analyzer at {ANALYZER}"]
    payload = {
        "files": [{"path": rel, "abs": abs_path} for rel, abs_path in files],
    }
    env = os.environ.copy()
    try:
        completed = subprocess.run(
            [node, str(ANALYZER)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
    except OSError as exc:
        return [], [f"failed to start Node.js TypeScript analyzer: {exc}"]
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or "unknown error"
        return [], [f"TypeScript analyzer failed: {detail}"]
    try:
        parsed = parse_analyzer_output(completed.stdout)
    except ValueError as exc:
        return [], [str(exc)]
    findings = [
        Finding(
            rule_id=item.rule_id,
            severity=_as_severity(item.severity),
            path=item.path,
            line=item.line,
            column=item.column,
            message=item.message,
            hint=item.hint,
            language=item.language,
        )
        for item in parsed.findings
    ]
    return findings, parsed.errors


@dataclass
class ParsedAnalyzerOutput:
    findings: list[AnalyzerFinding]
    errors: list[str]


def parse_analyzer_output(raw: str) -> ParsedAnalyzerOutput:
    try:
        loaded = validate_json(json.loads(raw))
    except json.JSONDecodeError as exc:
        raise ValueError("TypeScript analyzer returned invalid JSON") from exc
    findings_raw = _lookup(loaded, "findings")
    errors_raw = _lookup(loaded, "errors")
    if findings_raw is None:
        findings_raw = []
    if errors_raw is None:
        errors_raw = []
    if not isinstance(findings_raw, list) or not isinstance(errors_raw, list):
        raise ValueError("TypeScript analyzer returned an invalid payload")
    findings: list[AnalyzerFinding] = []
    for item in findings_raw:
        findings.append(_parse_finding(item))
    errors: list[str] = []
    for item in errors_raw:
        if not isinstance(item, str):
            raise ValueError("TypeScript analyzer error entries must be strings")
        errors.append(item)
    return ParsedAnalyzerOutput(findings=findings, errors=errors)


def validate_json(value: object) -> object:
    if not isinstance(value, dict):
        raise ValueError("TypeScript analyzer returned a non-object payload")
    return value


def _lookup(table: object, key: str) -> object | None:
    if not isinstance(table, dict):
        return None
    for item_key, item_value in table.items():
        if item_key == key:
            return item_value
    return None


def _parse_finding(item: object) -> AnalyzerFinding:
    if not isinstance(item, dict):
        raise ValueError("TypeScript analyzer finding must be an object")
    return AnalyzerFinding(
        rule_id=_require_str(item, "rule_id"),
        severity=_as_severity(_require_str(item, "severity")),
        path=_require_str(item, "path"),
        line=_require_int(item, "line"),
        column=_require_int(item, "column"),
        message=_require_str(item, "message"),
        hint=_require_str(item, "hint"),
        language=_require_str(item, "language"),
    )


def _require_str(item: object, key: str) -> str:
    value = _lookup(item, key)
    if not isinstance(value, str):
        raise ValueError(f"finding field {key} must be a string")
    return value


def _require_int(item: object, key: str) -> int:
    value = _lookup(item, key)
    if not isinstance(value, int):
        raise ValueError(f"finding field {key} must be an integer")
    return value


def _as_severity(value: str) -> Severity:
    if value in {"error", "warning", "info", "off"}:
        return cast(Severity, value)
    raise ValueError(f"invalid severity from analyzer: {value}")
