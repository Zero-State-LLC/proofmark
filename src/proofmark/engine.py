from __future__ import annotations

import time
from pathlib import Path

from proofmark.analyzers.python import analyze_python
from proofmark.analyzers.structural import analyze_structural
from proofmark.analyzers.typescript import analyze_typescript_files
from proofmark.config import Config
from proofmark.models import Finding, ScanResult, Severity
from proofmark.report import apply_severity
from proofmark.rules import EXTENSION_LANGUAGE, LANGUAGE_SUPPORT, RULES


def scan(paths: list[Path], config: Config) -> ScanResult:
    started = time.perf_counter()
    result = ScanResult()
    files = list(_iter_files(paths, config))
    python_files: list[tuple[str, Path]] = []
    ts_files: list[tuple[str, str]] = []
    structural_files: list[tuple[str, Path, str]] = []

    for path in files:
        language = EXTENSION_LANGUAGE.get(path.suffix.lower())
        if language is None:
            continue
        relative = _relative(path, config.root)
        if not config.language_enabled(language):
            result.files_skipped += 1
            continue
        support = LANGUAGE_SUPPORT.get(language, "unsupported")
        if support == "unsupported":
            result.unsupported_files.setdefault(language, []).append(relative)
            result.files_skipped += 1
            continue
        if language == "python":
            python_files.append((relative, path))
        elif language in {"typescript", "javascript"}:
            ts_files.append((relative, str(path.resolve())))
        else:
            structural_files.append((relative, path, language))

    raw_findings: list[Finding] = []

    for relative, path in python_files:
        source = path.read_text(encoding="utf-8")
        raw_findings.extend(analyze_python(relative, source))
        result.files_scanned += 1

    if ts_files:
        ts_findings, ts_errors = analyze_typescript_files(ts_files)
        raw_findings.extend(ts_findings)
        result.errors.extend(ts_errors)
        if not ts_errors:
            result.files_scanned += len(ts_files)
        else:
            result.files_skipped += len(ts_files)

    for relative, path, language in structural_files:
        source = path.read_text(encoding="utf-8")
        raw_findings.extend(analyze_structural(relative, source, language))
        result.files_scanned += 1

    seen: set[tuple[str, str, int, int, str]] = set()
    for finding in raw_findings:
        if finding.rule_id != "PM000" and finding.rule_id not in RULES:
            continue
        severity = (
            finding.severity
            if finding.rule_id == "PM000"
            else config.severity_for(finding.rule_id)
        )
        adjusted = apply_severity(finding, severity)
        if adjusted is None:
            continue
        key = (
            adjusted.path,
            adjusted.rule_id,
            adjusted.line,
            adjusted.column,
            adjusted.message,
        )
        if key in seen:
            continue
        seen.add(key)
        result.findings.append(adjusted)

    result.elapsed_ms = (time.perf_counter() - started) * 1000
    return result


def _iter_files(paths: list[Path], config: Config) -> list[Path]:
    collected: list[Path] = []
    roots = paths or [config.root]
    for raw in roots:
        path = raw if raw.is_absolute() else (Path.cwd() / raw)
        path = path.resolve()
        if path.is_file():
            relative = _relative(path, config.root)
            if not config.is_excluded(relative):
                collected.append(path)
            continue
        if not path.is_dir():
            continue
        for child in sorted(path.rglob("*")):
            if not child.is_file():
                continue
            relative = _relative(child, config.root)
            if config.is_excluded(relative):
                continue
            if child.suffix.lower() in EXTENSION_LANGUAGE:
                collected.append(child)
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in collected:
        if path not in seen:
            seen.add(path)
            unique.append(path)
    return unique


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()
