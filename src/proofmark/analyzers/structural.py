from __future__ import annotations

from dataclasses import dataclass

from proofmark.ignores import file_is_ignored, is_ignored
from proofmark.models import Finding
from proofmark.rules import RULES, STATUS_NAMES


@dataclass
class Token:
    token_type: str
    value: str
    line: int
    column: int


def analyze_structural(path: str, source: str, language: str) -> list[Finding]:
    if file_is_ignored(source):
        return []
    tokens = tokenize(source, language)
    findings: list[Finding] = []
    checker = CHECKERS.get(language)
    if checker is None:
        return []
    checker(path, source, tokens, findings)
    return findings


def tokenize(source: str, language: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    line = 1
    column = 1
    length = len(source)
    hash_comment = language == "gdscript"
    slash_comment = language != "gdscript"

    def advance(count: int = 1) -> None:
        nonlocal i, line, column
        for _ in range(count):
            if i < length and source[i] == "\n":
                line += 1
                column = 1
            else:
                column += 1
            i += 1

    while i < length:
        char = source[i]
        if char in " \t\r":
            advance()
            continue
        if char == "\n":
            advance()
            continue
        if hash_comment and char == "#":
            while i < length and source[i] != "\n":
                advance()
            continue
        if slash_comment and char == "/" and i + 1 < length and source[i + 1] == "/":
            while i < length and source[i] != "\n":
                advance()
            continue
        if slash_comment and char == "/" and i + 1 < length and source[i + 1] == "*":
            advance(2)
            while i + 1 < length and not (source[i] == "*" and source[i + 1] == "/"):
                advance()
            if i + 1 < length:
                advance(2)
            continue
        if char in {'"', "'"}:
            quote = char
            start_line, start_col = line, column
            advance()
            value: list[str] = []
            while i < length and source[i] != quote:
                if source[i] == "\\" and i + 1 < length:
                    value.append(source[i + 1])
                    advance(2)
                    continue
                value.append(source[i])
                advance()
            if i < length:
                advance()
            tokens.append(Token("string", "".join(value), start_line, start_col))
            continue
        if char.isalpha() or char == "_":
            start_line, start_col = line, column
            start = i
            while i < length and (source[i].isalnum() or source[i] == "_"):
                advance()
            tokens.append(Token("ident", source[start:i], start_line, start_col))
            continue
        tokens.append(Token("symbol", char, line, column))
        advance()
    return tokens


def add(
    findings: list[Finding],
    source: str,
    path: str,
    language: str,
    rule_id: str,
    token: Token,
    message: str,
    hint: str,
) -> None:
    if is_ignored(source, token.line, rule_id):
        return
    findings.append(
        Finding(
            rule_id=rule_id,
            severity=RULES[rule_id].default_severity,
            path=path,
            line=token.line,
            column=token.column,
            message=message,
            hint=hint,
            language=language,
        )
    )


def window_values(tokens: list[Token], index: int, size: int = 12) -> list[str]:
    return [token.value for token in tokens[index : index + size]]


def check_status_field(
    path: str,
    source: str,
    tokens: list[Token],
    findings: list[Finding],
    language: str,
    type_names: set[str],
) -> None:
    for index, token in enumerate(tokens):
        if token.value not in STATUS_NAMES:
            continue
        if index + 2 >= len(tokens):
            continue
        if tokens[index + 1].value == ":" and tokens[index + 2].value in type_names:
            add(
                findings,
                source,
                path,
                language,
                "PM005",
                token,
                f'"{token.value}" is a stringly status field',
                "use an enum or closed set of allowed values",
            )


def check_rust(
    path: str, source: str, tokens: list[Token], findings: list[Finding]
) -> None:
    for index, token in enumerate(tokens):
        values = window_values(tokens, index, 12)
        if token.value == "HashMap" and "String" in values and (
            "Value" in values or "Any" in values
        ):
            add(
                findings,
                source,
                path,
                "rust",
                "PM002",
                token,
                "HashMap of untyped values used as a record",
                "replace the map with a struct that names each field",
            )
        if token.value == "Value" and index > 0 and tokens[index - 1].value == ":":
            add(
                findings,
                source,
                path,
                "rust",
                "PM003",
                token,
                "serde_json::Value used as an untyped value",
                "deserialize into a struct with serde",
            )
        if token.value in {"from_str", "from_slice", "from_value"}:
            nearby = window_values(tokens, max(index - 6, 0), 18)
            if "Value" in nearby:
                add(
                    findings,
                    source,
                    path,
                    "rust",
                    "PM006",
                    token,
                    "JSON parsed into an untyped structure without a typed decoder",
                    "use serde_json::from_str::<MyStruct>",
                )
        if token.value == "Any" and index > 0 and tokens[index - 1].value in {"dyn", ":"}:
            add(
                findings,
                source,
                path,
                "rust",
                "PM003",
                token,
                "dyn Any used as an escape hatch",
                "replace Any with a concrete type or trait",
            )
    check_status_field(path, source, tokens, findings, "rust", {"String"})


def check_swift(
    path: str, source: str, tokens: list[Token], findings: list[Finding]
) -> None:
    for index, token in enumerate(tokens):
        values = window_values(tokens, index, 8)
        if token.value == "[" and "String" in values and "Any" in values:
            add(
                findings,
                source,
                path,
                "swift",
                "PM002",
                token,
                "[String: Any] used as an untyped record",
                "decode into a struct that names each field",
            )
        if token.value == "Any" and index > 0 and tokens[index - 1].value == ":":
            add(
                findings,
                source,
                path,
                "swift",
                "PM003",
                token,
                "Any used in a typed position",
                "replace Any with the actual type",
            )
        if token.value == "jsonObject":
            add(
                findings,
                source,
                path,
                "swift",
                "PM006",
                token,
                "JSONSerialization.jsonObject returns an untyped value",
                "use JSONDecoder and a Decodable struct",
            )
    check_status_field(path, source, tokens, findings, "swift", {"String"})


def check_csharp(
    path: str, source: str, tokens: list[Token], findings: list[Finding]
) -> None:
    for index, token in enumerate(tokens):
        values = window_values(tokens, index, 10)
        if token.value == "Dictionary" and "string" in values and (
            "object" in values or "dynamic" in values
        ):
            add(
                findings,
                source,
                path,
                "csharp",
                "PM002",
                token,
                "Dictionary of object or dynamic used as a record",
                "replace the dictionary with a class or record type",
            )
        if token.value == "dynamic":
            add(
                findings,
                source,
                path,
                "csharp",
                "PM003",
                token,
                "dynamic disables static checking",
                "replace dynamic with the actual type",
            )
        if token.value in {"JObject", "JsonElement", "ExpandoObject"}:
            add(
                findings,
                source,
                path,
                "csharp",
                "PM006",
                token,
                f"{token.value} is an untyped JSON structure",
                "deserialize into a class or record",
            )
        if token.value == "Deserialize" and "dynamic" in window_values(tokens, index, 8):
            add(
                findings,
                source,
                path,
                "csharp",
                "PM008",
                token,
                "JSON deserialized as dynamic",
                "deserialize into a class or record",
            )
    check_status_field(path, source, tokens, findings, "csharp", {"string"})


def check_kotlin(
    path: str, source: str, tokens: list[Token], findings: list[Finding]
) -> None:
    for index, token in enumerate(tokens):
        values = window_values(tokens, index, 10)
        if token.value in {"Map", "MutableMap", "HashMap"} and "String" in values and (
            "Any" in values
        ):
            add(
                findings,
                source,
                path,
                "kotlin",
                "PM002",
                token,
                "Map of Any used as an untyped record",
                "replace the map with a data class that names each field",
            )
        if token.value == "Any" and index > 0 and tokens[index - 1].value == ":":
            add(
                findings,
                source,
                path,
                "kotlin",
                "PM003",
                token,
                "Any used in a typed position",
                "replace Any with the actual type",
            )
        if token.value in {"JSONObject", "JSONArray"}:
            add(
                findings,
                source,
                path,
                "kotlin",
                "PM006",
                token,
                f"{token.value} is an untyped JSON structure",
                "decode into a data class with a typed serializer",
            )
        if token.value == "as" and index + 1 < len(tokens) and tokens[index + 1].value == "Any":
            add(
                findings,
                source,
                path,
                "kotlin",
                "PM008",
                token,
                "cast to Any erases the value type",
                "cast to the real type or decode into a data class",
            )
    check_status_field(path, source, tokens, findings, "kotlin", {"String"})


def check_gdscript(
    path: str, source: str, tokens: list[Token], findings: list[Finding]
) -> None:
    for index, token in enumerate(tokens):
        if token.value == "Dictionary":
            add(
                findings,
                source,
                path,
                "gdscript",
                "PM002",
                token,
                "Dictionary used as an untyped record",
                "replace the Dictionary with a typed class or named fields",
            )
        if token.value == "Variant":
            add(
                findings,
                source,
                path,
                "gdscript",
                "PM003",
                token,
                "Variant used as an untyped value",
                "replace Variant with the actual type",
            )
        if token.value == "parse_string" or (
            token.value == "parse" and index > 0 and tokens[index - 1].value == "."
        ):
            nearby = window_values(tokens, max(index - 4, 0), 8)
            if "JSON" in nearby:
                add(
                    findings,
                    source,
                    path,
                    "gdscript",
                    "PM006",
                    token,
                    "JSON parsed into an untyped structure without validation",
                    "validate the parsed value into typed fields",
                )
        if token.value == "func" and index + 1 < len(tokens):
            name = tokens[index + 1]
            if name.token_type == "ident" and not name.value.startswith("_"):
                _check_gdscript_func(path, source, tokens, index, findings)
        if (
            token.token_type == "symbol"
            and token.value == "["
            and index + 1 < len(tokens)
            and tokens[index + 1].token_type == "string"
            and index > 0
            and tokens[index - 1].token_type == "ident"
        ):
            add(
                findings,
                source,
                path,
                "gdscript",
                "PM001",
                token,
                f'string key "{tokens[index + 1].value}" used on a Dictionary-style record',
                "use a typed object and named properties",
            )
    check_status_field(path, source, tokens, findings, "gdscript", {"String"})


def _check_gdscript_func(
    path: str,
    source: str,
    tokens: list[Token],
    index: int,
    findings: list[Finding],
) -> None:
    name = tokens[index + 1]
    cursor = index + 2
    if cursor >= len(tokens) or tokens[cursor].value != "(":
        return
    cursor += 1
    missing = False
    saw_param = False
    while cursor < len(tokens) and tokens[cursor].value != ")":
        token = tokens[cursor]
        if token.token_type == "ident" and token.value not in {"int", "float", "bool", "String"}:
            saw_param = True
            annotated = (
                cursor + 1 < len(tokens) and tokens[cursor + 1].value == ":"
            )
            if not annotated:
                missing = True
        cursor += 1
    has_return = False
    if cursor + 2 < len(tokens) and tokens[cursor + 1].value == "-" and tokens[cursor + 2].value == ">":
        has_return = True
    if missing or (saw_param and not has_return) or (not has_return):
        add(
            findings,
            source,
            path,
            "gdscript",
            "PM004",
            name,
            f'public function "{name.value}" is missing annotations',
            "annotate every public parameter and the return type",
        )


CHECKERS = {
    "rust": check_rust,
    "swift": check_swift,
    "csharp": check_csharp,
    "kotlin": check_kotlin,
    "gdscript": check_gdscript,
}
