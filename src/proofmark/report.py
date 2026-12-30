from __future__ import annotations

import json
from collections import Counter

from proofmark import __version__
from proofmark.models import Finding, ScanResult, Severity
from proofmark.rules import LANGUAGE_SUPPORT, RULES


def render_human(result: ScanResult) -> str:
    lines: list[str] = []
    ordered = sorted(
        result.findings,
        key=lambda item: (item.path, item.line, item.column, item.rule_id),
    )
    for finding in ordered:
        lines.append(
            f"{finding.path}:{finding.line}:{finding.column}: "
            f"{finding.severity} {finding.rule_id}: {finding.message}"
        )
        if finding.hint:
            lines.append(f"  help: {finding.hint}")
    counts: Counter[str] = Counter(finding.severity for finding in result.findings)
    lines.append(
        "Proofmark scanned {files} files in {elapsed:.1f} ms: "
        "{errors} errors, {warnings} warnings, {infos} info".format(
            files=result.files_scanned,
            elapsed=result.elapsed_ms,
            errors=counts.get("error", 0),
            warnings=counts.get("warning", 0),
            infos=counts.get("info", 0),
        )
    )
    if result.unsupported_files:
        for language, paths in sorted(result.unsupported_files.items()):
            support = LANGUAGE_SUPPORT.get(language, "unsupported")
            lines.append(
                f"{language}: {support}, skipped {len(paths)} file(s)"
            )
    for error in result.errors:
        lines.append(f"error: {error}")
    lines.append(
        "Proofmark runs alongside existing tests and CI. It does not replace them."
    )
    return "\n".join(lines) + "\n"


def render_json(result: ScanResult) -> str:
    counts: Counter[str] = Counter(finding.severity for finding in result.findings)
    payload = {
        "tool": "proofmark",
        "version": __version__,
        "elapsed_ms": round(result.elapsed_ms, 3),
        "files_scanned": result.files_scanned,
        "files_skipped": result.files_skipped,
        "summary": {
            "error": counts.get("error", 0),
            "warning": counts.get("warning", 0),
            "info": counts.get("info", 0),
        },
        "findings": [finding.to_dict() for finding in result.findings],
        "unsupported_files": result.unsupported_files,
        "language_support": LANGUAGE_SUPPORT,
        "errors": result.errors,
        "note": (
            "Proofmark runs alongside existing tests and CI. It does not replace them."
        ),
    }
    return json.dumps(payload, indent=2) + "\n"


def render_rules() -> str:
    lines = ["Proofmark rules", ""]
    for rule in RULES.values():
        lines.append(f"{rule.rule_id} {rule.name} (default: {rule.default_severity})")
        lines.append(f"  {rule.summary}")
        lines.append(f"  languages: {', '.join(rule.languages)}")
        lines.append("")
    return "\n".join(lines)


def exit_code(result: ScanResult, fail_on_warning: bool) -> int:
    if result.errors:
        return 2
    if any(finding.severity == "error" for finding in result.findings):
        return 1
    if fail_on_warning and any(
        finding.severity == "warning" for finding in result.findings
    ):
        return 1
    return 0


def apply_severity(finding: Finding, severity: Severity) -> Finding | None:
    if severity == "off":
        return None
    return Finding(
        rule_id=finding.rule_id,
        severity=severity,
        path=finding.path,
        line=finding.line,
        column=finding.column,
        message=finding.message,
        hint=finding.hint,
        language=finding.language,
    )
