# Proofmark

Proofmark is a reusable command-line linter that flags loose typing agents tend to introduce: string-keyed dict and object access used as records, untyped maps passed across function boundaries, `Any` and `any`, missing public annotations, stringly status fields, and JSON parsed without validation.

It is a fast proof step that runs **alongside** existing tests, builds, and CI. Proofmark does not skip, replace, weaken, or delete those checks.

The idea comes from treating strict types as a cheap proof before merge. The linter reports the loose shapes. Tests and the rest of CI still run.

## Language support

| Language | Support | Analysis |
| --- | --- | --- |
| Python | Supported | AST (`ast` module) |
| TypeScript | Supported | AST (TypeScript compiler API) |
| JavaScript | Supported | AST (TypeScript compiler API, reduced annotation rules) |
| Rust | Supported with structural checks | Token-based, not a full type checker |
| Swift | Supported with structural checks | Token-based, not a full type checker |
| C# | Supported with structural checks | Token-based, not a full type checker |
| Kotlin | Supported with structural checks | Token-based, not a full type checker |
| GDScript | Supported with structural checks | Token-based, not a full type checker |
| C | Unsupported | Files are skipped and reported as unsupported |

Proofmark does not claim C support. Structural languages get useful pattern checks, and they are not equivalent to the Python and TypeScript AST analysis.

## Install

Proofmark needs Python 3.10 or newer. TypeScript and JavaScript analysis also need Node.js 18 or newer and the `typescript` package.

```bash
python -m pip install .
npm install
```

From a clone of this repository:

```bash
python -m pip install -e .
npm install
```

## Local use

```bash
proofmark .
proofmark src tests
proofmark --format json src
proofmark --list-rules
proofmark --list-languages
proofmark --fail-on-warning src
```

Exit codes:

- `0`: no error findings
- `1`: one or more error findings, or warnings when `--fail-on-warning` is set
- `2`: config, parse, or runtime failure

Human output prints `path:line:column: severity RULE: message` plus a help hint. JSON output includes findings, counts, elapsed milliseconds, language support, and any unsupported files.

## Configuration

Place `proofmark.toml` at the repository root:

```toml
[proofmark]
include = ["src"]
exclude = ["generated/**"]
ignore = ["legacy/**"]
fail_on_warning = false

[languages]
python = true
typescript = true
javascript = true
rust = true
swift = true
csharp = true
kotlin = true
gdscript = true
c = false

[rules]
PM001 = "error"
PM005 = "warning"
PM007 = "off"
```

Defaults exclude common vendor and build directories such as `node_modules`, `.venv`, `dist`, and `target`.

Inline ignores:

```python
data = json.loads(raw)  # proofmark: ignore PM006
# proofmark: ignore-file
```

```typescript
const data = JSON.parse(raw); // proofmark: ignore PM006
```

## CI use

Proofmark is additive. Keep the existing test and build jobs. Add Proofmark as one more required check.

Reusable workflow, pinned by tag or SHA:

```yaml
jobs:
  proofmark:
    uses: OWNER/REPO/.github/workflows/proofmark.yml@v0.1.0
    with:
      paths: "."
```

Composite action, pinned by tag or SHA:

```yaml
jobs:
  proofmark:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: OWNER/REPO@v0.1.0
        with:
          paths: src
```

Replace `OWNER/REPO` with this repository once it has a published name. Until then, install from the clone URL and run `proofmark` in the existing workflow.

A caller can keep its current jobs:

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pytest
  proofmark:
    uses: OWNER/REPO/.github/workflows/proofmark.yml@COMMIT_SHA
```

## How an agent should fix findings

Read each finding and add a real type. Do not silence the rule unless the line is generated or intentionally dynamic.

1. Replace `data["name"]` with a field on a `TypedDict`, dataclass, Pydantic model, interface, struct, or class.
2. Replace `dict[str, Any]`, `Record<string, any>`, `[String: Any]`, and similar boundary types with that record.
3. Replace `Any`, `any`, `dynamic`, and `Variant` with the actual type or a union of known types.
4. Annotate every public parameter and return value.
5. Replace status strings with an enum, `Literal`, or string union.
6. Parse JSON through a validator or typed decoder before reading fields.
7. Return a typed value instead of a bare dict or object literal.
8. Remove `cast(Any, ...)`, `as any`, and similar erasures.

After the types land, run Proofmark again, then run the existing tests.

## Rules

See [docs/rules.md](docs/rules.md) for the full catalog.

| Id | Name | Default |
| --- | --- | --- |
| PM001 | string-key-record-access | error |
| PM002 | untyped-dict-boundary | error |
| PM003 | any-or-untyped | error |
| PM004 | missing-public-annotations | error |
| PM005 | stringly-status | warning |
| PM006 | unvalidated-json | error |
| PM007 | dict-literal-record | warning |
| PM008 | type-erasing-cast | error |
| PM009 | untyped-variadic | warning |
| PM010 | open-index-signature | error |

## Tests and runtime

```bash
python -m unittest discover -s tests -v
proofmark --format json tests/fixtures
```

The JSON report includes `elapsed_ms` for the scan. This repository excludes `tests/fixtures` from the default root scan, and `tests/fixtures/proofmark.toml` lets a fixture scan run on its own. Fixture runtime is measured on each CI run.

## Limitations

- Python and TypeScript use real syntax trees. The other supported languages use token checks and can miss unusual syntax or report a pattern that a full type checker would understand.
- JavaScript does not require annotations by default. It still flags unvalidated `JSON.parse`, string-key record access on untyped values, and `any` where it appears.
- Proofmark is not a type checker and not a substitute for tests.
- C is unsupported.
- TypeScript and JavaScript analysis needs Node.js and the `typescript` package.
