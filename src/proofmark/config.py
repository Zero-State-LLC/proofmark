from __future__ import annotations

import fnmatch
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from proofmark.models import Severity
from proofmark.rules import RULES

DEFAULT_EXCLUDES = (
    "**/.git/**",
    "**/.hg/**",
    "**/.svn/**",
    "**/.venv/**",
    "**/venv/**",
    "**/node_modules/**",
    "**/dist/**",
    "**/build/**",
    "**/target/**",
    "**/__pycache__/**",
    "**/.mypy_cache/**",
    "**/.pytest_cache/**",
    "**/.ruff_cache/**",
    "**/coverage/**",
    "**/.next/**",
    "**/vendor/**",
)

CONFIG_NAMES = ("proofmark.toml", ".proofmark.toml")
SEVERITIES = frozenset({"error", "warning", "info", "off"})


@dataclass
class Config:
    root: Path
    include: list[str] = field(default_factory=lambda: ["."])
    exclude: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDES))
    severities: dict[str, str] = field(default_factory=dict)
    languages: dict[str, bool] = field(default_factory=dict)
    ignore_files: list[str] = field(default_factory=list)
    fail_on_warning: bool = False
    source_path: Path | None = None

    def severity_for(self, rule_id: str) -> Severity:
        if rule_id in self.severities:
            value = self.severities[rule_id]
            if value in {"error", "warning", "info", "off"}:
                return value
        return RULES[rule_id].default_severity

    def language_enabled(self, language: str) -> bool:
        if language in self.languages:
            return self.languages[language]
        return True

    def is_excluded(self, relative: str) -> bool:
        posix = relative.replace("\\", "/")
        for pattern in self.exclude + self.ignore_files:
            if _match(posix, pattern):
                return True
        return False


def _match(path: str, pattern: str) -> bool:
    normalized = pattern.replace("\\", "/")
    if fnmatch.fnmatch(path, normalized):
        return True
    if fnmatch.fnmatch(path, normalized.rstrip("/")):
        return True
    if not normalized.startswith("**/") and fnmatch.fnmatch(path, f"**/{normalized}"):
        return True
    parts = path.split("/")
    for index in range(len(parts)):
        candidate = "/".join(parts[index:])
        if fnmatch.fnmatch(candidate, normalized):
            return True
    return False


def find_config(start: Path) -> Path | None:
    current = start.resolve()
    if current.is_file():
        current = current.parent
    for directory in (current, *current.parents):
        for name in CONFIG_NAMES:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


def load_config(root: Path, config_path: Path | None = None) -> Config:
    resolved_root = root.resolve()
    path = config_path
    if path is None:
        path = find_config(resolved_root)
    config = Config(root=resolved_root)
    if path is None:
        return config
    parsed = tomllib.loads(path.read_text(encoding="utf-8"))
    table = _table_from_toml(parsed)
    if table.include is not None:
        config.include = table.include
    if table.exclude is not None:
        config.exclude = list(DEFAULT_EXCLUDES) + table.exclude
    if table.ignore is not None:
        config.ignore_files = table.ignore
    if table.languages is not None:
        config.languages = table.languages
    rules = table.rules if table.rules is not None else table.severities
    if rules is not None:
        for rule_id, severity in rules.items():
            if rule_id not in RULES:
                raise ValueError(f"unknown rule id in config: {rule_id}")
            if severity not in SEVERITIES:
                raise ValueError(f"invalid severity for {rule_id}: {severity}")
            config.severities[rule_id] = severity
    if table.fail_on_warning is not None:
        config.fail_on_warning = table.fail_on_warning
    config.source_path = path
    config.root = path.parent.resolve()
    return config


@dataclass
class ParsedTable:
    include: list[str] | None = None
    exclude: list[str] | None = None
    ignore: list[str] | None = None
    languages: dict[str, bool] | None = None
    rules: dict[str, str] | None = None
    severities: dict[str, str] | None = None
    fail_on_warning: bool | None = None


def _table_from_toml(parsed: object) -> ParsedTable:
    if not isinstance(parsed, dict):
        raise ValueError("proofmark config must be a table")
    raw_table: object = _lookup(parsed, "proofmark")
    if raw_table is None:
        raw_table = parsed
    if not isinstance(raw_table, dict):
        raise ValueError("proofmark config must be a table")
    table = ParsedTable()
    table.include = _string_list(raw_table, "include")
    table.exclude = _string_list(raw_table, "exclude")
    table.ignore = _string_list(raw_table, "ignore")
    table.languages = _bool_map(raw_table, "languages")
    table.rules = _str_map(raw_table, "rules")
    table.severities = _str_map(raw_table, "severities")
    if raw_table is not parsed:
        outer_rules = _str_map(parsed, "rules")
        if outer_rules is not None:
            if table.rules is not None or table.severities is not None:
                raise ValueError("use either top-level [rules] or rules inside [proofmark], not both")
            table.rules = outer_rules
    fail_value = _lookup(raw_table, "fail_on_warning")
    if isinstance(fail_value, bool):
        table.fail_on_warning = fail_value
    return table


def _lookup(table: object, key: str) -> object | None:
    if not isinstance(table, dict):
        return None
    for item_key, item_value in table.items():
        if item_key == key:
            return item_value
    return None


def _string_list(table: object, key: str) -> list[str] | None:
    value = _lookup(table, key)
    if value is None:
        return None
    if not isinstance(value, list):
        raise ValueError(f"{key} must be a list of strings")
    items: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"{key} must be a list of strings")
        items.append(item)
    return items


def _bool_map(table: object, key: str) -> dict[str, bool] | None:
    value = _lookup(table, key)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be a table")
    result: dict[str, bool] = {}
    for item_key, item_value in value.items():
        if not isinstance(item_key, str) or not isinstance(item_value, bool):
            raise ValueError(f"{key} must map strings to booleans")
        result[item_key] = item_value
    return result


def _str_map(table: object, key: str) -> dict[str, str] | None:
    value = _lookup(table, key)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be a table")
    result: dict[str, str] = {}
    for item_key, item_value in value.items():
        if not isinstance(item_key, str) or not isinstance(item_value, str):
            raise ValueError(f"{key} must map strings to strings")
        result[item_key] = item_value
    return result
