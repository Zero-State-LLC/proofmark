from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypedDict

Severity = Literal["error", "warning", "info", "off"]
SupportLevel = Literal["ast", "structural", "unsupported"]


class FindingDict(TypedDict):
    rule_id: str
    severity: Severity
    path: str
    line: int
    column: int
    message: str
    hint: str
    language: str


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: Severity
    path: str
    line: int
    column: int
    message: str
    hint: str
    language: str

    def to_dict(self) -> FindingDict:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "path": self.path,
            "line": self.line,
            "column": self.column,
            "message": self.message,
            "hint": self.hint,
            "language": self.language,
        }


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    files_scanned: int = 0
    files_skipped: int = 0
    unsupported_files: dict[str, list[str]] = field(default_factory=dict)
    elapsed_ms: float = 0.0
    errors: list[str] = field(default_factory=list)
