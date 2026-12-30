from __future__ import annotations

import re

FILE_IGNORE = re.compile(r"proofmark:\s*ignore-file\b")
LINE_IGNORE = re.compile(r"proofmark:\s*ignore(?:\s+([A-Z0-9, ]+))?")


def file_is_ignored(source: str) -> bool:
    for line in source.splitlines()[:20]:
        if FILE_IGNORE.search(line):
            return True
    return False


def ignored_rules_on_line(source: str, line: int) -> set[str] | None:
    lines = source.splitlines()
    if line < 1 or line > len(lines):
        return set()
    candidates = [lines[line - 1]]
    if line >= 2:
        candidates.append(lines[line - 2])
    ignored: set[str] = set()
    saw_ignore = False
    saw_bare = False
    for text in candidates:
        match = LINE_IGNORE.search(text)
        if not match:
            continue
        saw_ignore = True
        raw = match.group(1)
        if not raw:
            saw_bare = True
            continue
        for part in raw.split(","):
            rule_id = part.strip()
            if rule_id:
                ignored.add(rule_id)
    if not saw_ignore:
        return set()
    if saw_bare:
        return None
    return ignored


def is_ignored(source: str, line: int, rule_id: str) -> bool:
    ignored = ignored_rules_on_line(source, line)
    if ignored is None:
        return True
    return rule_id in ignored
