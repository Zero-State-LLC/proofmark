from __future__ import annotations

from dataclasses import dataclass

from proofmark.models import Severity


@dataclass(frozen=True)
class Rule:
    rule_id: str
    name: str
    default_severity: Severity
    summary: str
    rationale: str
    bad_example: str
    good_example: str
    languages: tuple[str, ...]


RULES: dict[str, Rule] = {
    "PM001": Rule(
        rule_id="PM001",
        name="string-key-record-access",
        default_severity="error",
        summary="String-keyed access used as an untyped record field.",
        rationale=(
            "Agents often treat dicts and objects as bags of fields, for example "
            'data["name"] = value. That hides the real shape of the data and lets '
            "typos and missing keys slip past reviewers. A record type makes the "
            "field set explicit."
        ),
        bad_example='data["name"] = value',
        good_example="user.name = value  # user: User",
        languages=("python", "typescript", "javascript", "gdscript"),
    ),
    "PM002": Rule(
        rule_id="PM002",
        name="untyped-dict-boundary",
        default_severity="error",
        summary="Untyped dictionary or map passed across a function boundary.",
        rationale=(
            "A parameter or return typed as dict, Mapping, Record, or a map of Any "
            "moves an unknown shape into another function. Callers and callees then "
            "guess keys independently. Give the boundary a record, dataclass, "
            "TypedDict, interface, or struct."
        ),
        bad_example="def save(payload: dict[str, Any]) -> None: ...",
        good_example="def save(payload: UserPayload) -> None: ...",
        languages=(
            "python",
            "typescript",
            "javascript",
            "rust",
            "swift",
            "csharp",
            "kotlin",
            "gdscript",
        ),
    ),
    "PM003": Rule(
        rule_id="PM003",
        name="any-or-untyped",
        default_severity="error",
        summary="Any, any, dynamic, or equivalent escape hatch in a typed position.",
        rationale=(
            "Any and any disable checking for every value that flows through them. "
            "Agents insert them to silence errors. Replace them with the actual "
            "type, a union, or a validated model."
        ),
        bad_example="def load(raw: Any) -> Any: ...",
        good_example="def load(raw: UserPayload) -> User: ...",
        languages=(
            "python",
            "typescript",
            "javascript",
            "rust",
            "swift",
            "csharp",
            "kotlin",
            "gdscript",
        ),
    ),
    "PM004": Rule(
        rule_id="PM004",
        name="missing-public-annotations",
        default_severity="error",
        summary="Public function is missing parameter or return annotations.",
        rationale=(
            "A public function without types is an untyped API. Agents copy that "
            "shape and the looseness spreads. Annotate every public parameter and "
            "the return value."
        ),
        bad_example="def create_user(name, age): ...",
        good_example="def create_user(name: str, age: int) -> User: ...",
        languages=("python", "typescript", "javascript", "gdscript"),
    ),
    "PM005": Rule(
        rule_id="PM005",
        name="stringly-status",
        default_severity="warning",
        summary="Status, kind, or mode field typed as a bare string.",
        rationale=(
            "A status field typed as str or string accepts any spelling. Use an "
            "enum, Literal union, or string union so only known values compile."
        ),
        bad_example='status: str = "pending"',
        good_example='status: Literal["pending", "ready"] = "pending"',
        languages=(
            "python",
            "typescript",
            "javascript",
            "rust",
            "swift",
            "csharp",
            "kotlin",
            "gdscript",
        ),
    ),
    "PM006": Rule(
        rule_id="PM006",
        name="unvalidated-json",
        default_severity="error",
        summary="JSON parsed into an untyped structure without validation.",
        rationale=(
            "json.loads, JSON.parse, and similar calls return an unknown shape. "
            "Using that value as a record skips the proof step. Parse into a "
            "schema, model, or typed decoder."
        ),
        bad_example="data = json.loads(raw)",
        good_example="data = UserPayload.model_validate_json(raw)",
        languages=(
            "python",
            "typescript",
            "javascript",
            "rust",
            "swift",
            "csharp",
            "kotlin",
            "gdscript",
        ),
    ),
    "PM007": Rule(
        rule_id="PM007",
        name="dict-literal-record",
        default_severity="warning",
        summary="Dict or object literal returned or passed as an untyped record.",
        rationale=(
            "Returning {\"id\": ..., \"name\": ...} without a declared record type "
            "forces every caller to rediscover the keys. Construct a typed value."
        ),
        bad_example='return {"id": user_id, "name": name}',
        good_example="return User(id=user_id, name=name)",
        languages=("python", "typescript", "javascript"),
    ),
    "PM008": Rule(
        rule_id="PM008",
        name="type-erasing-cast",
        default_severity="error",
        summary="Cast or assertion that erases a value to Any or any.",
        rationale=(
            "cast(Any, value) and `as any` throw away the proof the rest of the "
            "file is trying to keep. Narrow or convert to a real type instead."
        ),
        bad_example="payload = cast(Any, raw)",
        good_example="payload = UserPayload.model_validate(raw)",
        languages=("python", "typescript", "javascript", "csharp", "kotlin"),
    ),
    "PM009": Rule(
        rule_id="PM009",
        name="untyped-variadic",
        default_severity="warning",
        summary="Untyped *args, **kwargs, or rest parameters on a public function.",
        rationale=(
            "Open-ended argument lists hide the real inputs. Prefer explicit "
            "parameters or a typed record for optional fields."
        ),
        bad_example="def emit(event: str, **kwargs): ...",
        good_example="def emit(event: str, payload: EventPayload) -> None: ...",
        languages=("python", "typescript", "javascript"),
    ),
    "PM010": Rule(
        rule_id="PM010",
        name="open-index-signature",
        default_severity="error",
        summary="Open index signature or map of any used as a record type.",
        rationale=(
            "Record<string, any> and {[key: string]: any} declare that every "
            "string is a valid field. That is the TypeScript form of an untyped "
            "dict. Write an interface with known keys."
        ),
        bad_example="type Payload = Record<string, any>",
        good_example="type Payload = { id: string; name: string }",
        languages=("typescript", "javascript"),
    ),
}


STATUS_NAMES = frozenset(
    {
        "status",
        "state",
        "kind",
        "mode",
        "role",
        "level",
        "phase",
        "stage",
        "severity",
        "priority",
    }
)


LANGUAGE_SUPPORT: dict[str, str] = {
    "python": "ast",
    "typescript": "ast",
    "javascript": "ast",
    "rust": "structural",
    "swift": "structural",
    "csharp": "structural",
    "kotlin": "structural",
    "gdscript": "structural",
    "c": "unsupported",
}


EXTENSION_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".rs": "rust",
    ".swift": "swift",
    ".cs": "csharp",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".gd": "gdscript",
    ".c": "c",
    ".h": "c",
}
