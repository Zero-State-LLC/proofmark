from __future__ import annotations

import argparse
import sys
from pathlib import Path

from proofmark import __version__
from proofmark.config import load_config
from proofmark.engine import scan
from proofmark.report import exit_code, render_human, render_json, render_rules
from proofmark.rules import LANGUAGE_SUPPORT


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="proofmark",
        description=(
            "Proofmark flags loose, stringly, and dict-shaped typing. "
            "It runs alongside existing tests and CI."
        ),
    )
    parser.add_argument("paths", nargs="*", help="files or directories to scan")
    parser.add_argument("--config", type=Path, help="path to proofmark.toml")
    parser.add_argument(
        "--format",
        choices=("human", "json"),
        default="human",
        help="output format",
    )
    parser.add_argument(
        "--fail-on-warning",
        action="store_true",
        help="treat warnings as failures",
    )
    parser.add_argument(
        "--list-rules",
        action="store_true",
        help="print the rule catalog and exit",
    )
    parser.add_argument(
        "--list-languages",
        action="store_true",
        help="print language support and exit",
    )
    parser.add_argument("--version", action="version", version=f"proofmark {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.list_rules:
        sys.stdout.write(render_rules())
        return 0
    if args.list_languages:
        for language, support in LANGUAGE_SUPPORT.items():
            sys.stdout.write(f"{language}: {support}\n")
        return 0
    start = Path(args.paths[0]) if args.paths else Path.cwd()
    try:
        config = load_config(start, args.config)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"proofmark: {exc}\n")
        return 2
    paths = [Path(item) for item in args.paths] if args.paths else [config.root]
    result = scan(paths, config)
    fail_on_warning = args.fail_on_warning or config.fail_on_warning
    if args.format == "json":
        sys.stdout.write(render_json(result))
    else:
        sys.stdout.write(render_human(result))
    return exit_code(result, fail_on_warning)


if __name__ == "__main__":
    raise SystemExit(main())
