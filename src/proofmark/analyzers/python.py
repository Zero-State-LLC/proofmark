from __future__ import annotations

import ast
from dataclasses import dataclass, field

from proofmark.ignores import file_is_ignored, is_ignored
from proofmark.models import Finding
from proofmark.rules import RULES, STATUS_NAMES

JSON_FUNCS = frozenset({"loads", "load"})
JSON_MODULES = frozenset({"json"})
VALIDATORS = frozenset(
    {
        "model_validate",
        "model_validate_json",
        "parse_obj",
        "parse_raw",
        "parse_file",
        "validate_python",
        "validate_json",
        "from_dict",
        "from_json",
        "load",
        "loads",
    }
)
LOOSE_DICT_NAMES = frozenset(
    {
        "dict",
        "Dict",
        "Mapping",
        "MutableMapping",
        "DefaultDict",
        "defaultdict",
        "ChainMap",
    }
)
ANY_NAMES = frozenset({"Any", "any"})
OBJECT_NAMES = frozenset({"object"})


@dataclass
class TypeInfo:
    category: str
    name: str = ""
    value_category: str = ""


@dataclass
class Scope:
    types: dict[str, TypeInfo] = field(default_factory=dict)
    parent: Scope | None = None

    def lookup(self, name: str) -> TypeInfo | None:
        current: Scope | None = self
        while current is not None:
            if name in current.types:
                return current.types[name]
            current = current.parent
        return None


class PythonAnalyzer(ast.NodeVisitor):
    def __init__(self, path: str, source: str) -> None:
        self.path = path
        self.source = source
        self.findings: list[Finding] = []
        self.scope = Scope()
        self.typed_dicts: set[str] = set()
        self.enums: set[str] = set()
        self.records: set[str] = set()
        self.parents: dict[ast.AST, ast.AST] = {}
        self.function_depth = 0
        self.current_function: ast.FunctionDef | ast.AsyncFunctionDef | None = None

    def analyze(self, tree: ast.AST) -> list[Finding]:
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                self.parents[child] = parent
        self._collect_types(tree)
        self.visit(tree)
        return self.findings

    def _collect_types(self, tree: ast.AST) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases = {_name_of(base) for base in node.bases}
                if "TypedDict" in bases:
                    self.typed_dicts.add(node.name)
                    self.records.add(node.name)
                if bases & {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}:
                    self.enums.add(node.name)
                    self.records.add(node.name)
                if _has_dataclass_decorator(node) or "NamedTuple" in bases:
                    self.records.add(node.name)
                self.records.add(node.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        public = _is_public_function(node, self.function_depth)
        if public:
            self._check_function_signature(node)
        previous_scope = self.scope
        previous_function = self.current_function
        self.scope = Scope(parent=previous_scope)
        self.current_function = node
        self.function_depth += 1
        for arg in _all_args(node):
            if arg.arg in {"self", "cls"}:
                continue
            info = classify_annotation(arg.annotation, self.typed_dicts, self.enums, self.records)
            self.scope.types[arg.arg] = info
        if node.returns is not None:
            self._check_annotation_tree(node.returns, node)
        for arg in _all_args(node):
            if arg.annotation is not None:
                self._check_annotation_tree(arg.annotation, arg)
        self.generic_visit(node)
        self.function_depth -= 1
        self.scope = previous_scope
        self.current_function = previous_function

    def _check_function_signature(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        missing: list[str] = []
        for arg in _all_args(node):
            if arg.arg in {"self", "cls"}:
                continue
            if arg.annotation is None:
                missing.append(arg.arg)
            else:
                info = classify_annotation(
                    arg.annotation, self.typed_dicts, self.enums, self.records
                )
                self._flag_boundary_type(arg, arg.arg, info)
                if arg.arg.lower() in STATUS_NAMES and info.category in {"str", "missing"}:
                    self._add(
                        "PM005",
                        arg,
                        f'parameter "{arg.arg}" is a stringly status field',
                        "use an Enum or Literal union of the allowed values",
                    )
        if node.returns is None and node.name not in {"__init__"}:
            missing.append("return")
        elif node.returns is not None:
            info = classify_annotation(
                node.returns, self.typed_dicts, self.enums, self.records
            )
            self._flag_boundary_type(node, "return", info)
        if missing:
            self._add(
                "PM004",
                node,
                f'public function "{node.name}" is missing annotations: {", ".join(missing)}',
                "annotate every public parameter and the return type",
            )
        if node.args.vararg is not None and node.args.vararg.annotation is None:
            self._add(
                "PM009",
                node.args.vararg,
                f'public function "{node.name}" has untyped *{node.args.vararg.arg}',
                "replace *args with explicit typed parameters",
            )
        if node.args.kwarg is not None:
            kw_info = classify_annotation(
                node.args.kwarg.annotation, self.typed_dicts, self.enums, self.records
            )
            if node.args.kwarg.annotation is None or kw_info.category in {
                "any",
                "loose_dict",
                "missing",
            }:
                self._add(
                    "PM009",
                    node.args.kwarg,
                    f'public function "{node.name}" has untyped **{node.args.kwarg.arg}',
                    "replace **kwargs with a TypedDict or explicit parameters",
                )

    def _flag_boundary_type(self, node: ast.AST, label: str, info: TypeInfo) -> None:
        if info.category == "any":
            self._add(
                "PM003",
                node,
                f"{label} uses Any",
                "replace Any with the actual type or a validated model",
            )
        elif info.category == "loose_dict":
            self._add(
                "PM002",
                node,
                f"{label} uses an untyped dictionary ({info.name or 'dict'})",
                "replace the dict with a TypedDict, dataclass, or model",
            )

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        info = classify_annotation(
            node.annotation, self.typed_dicts, self.enums, self.records
        )
        if isinstance(node.target, ast.Name):
            self.scope.types[node.target.id] = info
            if node.target.id.lower() in STATUS_NAMES and info.category == "str":
                self._add(
                    "PM005",
                    node,
                    f'"{node.target.id}" is a stringly status field',
                    "use an Enum or Literal union of the allowed values",
                )
        self._check_annotation_tree(node.annotation, node)
        if info.category == "any":
            self._add(
                "PM003",
                node,
                "annotation uses Any",
                "replace Any with the actual type or a validated model",
            )
        elif info.category == "loose_dict" and self.function_depth == 0:
            self._add(
                "PM002",
                node,
                f"module value uses an untyped dictionary ({info.name or 'dict'})",
                "replace the dict with a TypedDict, dataclass, or model",
            )
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        inferred = self._infer_value(node.value)
        for target in node.targets:
            if isinstance(target, ast.Name) and inferred is not None:
                self.scope.types[target.id] = inferred
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if _is_json_parse(node) and not self._json_is_validated(node):
            self._add(
                "PM006",
                node,
                "JSON parsed into an untyped structure without validation",
                "validate with a model, schema, or typed decoder before use",
            )
        if _is_cast_any(node):
            self._add(
                "PM008",
                node,
                "cast to Any erases the value type",
                "cast to the real type or validate the value",
            )
        if isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(
                node.args[0].value, str
            ):
                self._check_record_access(node.func.value, node, node.args[0].value)
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        key = _string_key(node.slice)
        if key is not None:
            self._check_record_access(node.value, node, key)
        self.generic_visit(node)

    def visit_Return(self, node: ast.Return) -> None:
        if (
            self.current_function is not None
            and _is_public_function(self.current_function, max(self.function_depth - 1, 0))
            and isinstance(node.value, ast.Dict)
            and _dict_has_string_keys(node.value)
        ):
            return_info = classify_annotation(
                self.current_function.returns,
                self.typed_dicts,
                self.enums,
                self.records,
            )
            if return_info.category in {"missing", "loose_dict", "any"}:
                self._add(
                    "PM007",
                    node,
                    "dict literal returned as an untyped record",
                    "return a dataclass, TypedDict, or model instance",
                )
        self.generic_visit(node)

    def _check_annotation_tree(self, node: ast.AST, site: ast.AST) -> None:
        for child in ast.walk(node):
            name = _name_of(child)
            if name in ANY_NAMES:
                self._add(
                    "PM003",
                    site,
                    "annotation uses Any",
                    "replace Any with the actual type or a validated model",
                )
                return

    def _check_record_access(self, base: ast.AST, site: ast.AST, key: str) -> None:
        info = self._infer_value(base)
        if info is None:
            info = TypeInfo("missing")
        if info.category in {"typed_dict", "record", "map", "enum"}:
            return
        if info.category in {"missing", "any", "loose_dict", "json", "object"}:
            self._add(
                "PM001",
                site,
                f'string key "{key}" used on an untyped record',
                "give the value a TypedDict, dataclass, or model and use attribute access",
            )

    def _infer_value(self, node: ast.AST) -> TypeInfo | None:
        if isinstance(node, ast.Name):
            found = self.scope.lookup(node.id)
            if found is not None:
                return found
            if node.id in self.typed_dicts:
                return TypeInfo("typed_dict", node.id)
            if node.id in self.records:
                return TypeInfo("record", node.id)
            return TypeInfo("missing", node.id)
        if isinstance(node, ast.Dict):
            return TypeInfo("loose_dict", "dict")
        if isinstance(node, ast.Call) and _is_json_parse(node):
            return TypeInfo("json", "json")
        if isinstance(node, ast.Call) and _name_of(node.func) in LOOSE_DICT_NAMES:
            return TypeInfo("loose_dict", "dict")
        if isinstance(node, ast.Call):
            ctor = _name_of(node.func)
            if ctor in self.typed_dicts:
                return TypeInfo("typed_dict", ctor)
            if ctor in self.records:
                return TypeInfo("record", ctor)
        if isinstance(node, ast.Attribute):
            return TypeInfo("missing", node.attr)
        if isinstance(node, ast.Subscript):
            parent = self._infer_value(node.value)
            if parent is not None and parent.category == "map":
                return TypeInfo(parent.value_category or "other")
            return TypeInfo("missing")
        return None

    def _json_is_validated(self, node: ast.Call) -> bool:
        parent = self.parents.get(node)
        if isinstance(parent, ast.Call):
            callee = parent.func
            if isinstance(callee, ast.Attribute) and callee.attr in VALIDATORS:
                if callee.attr in {"load", "loads"} and _name_of(callee.value) in JSON_MODULES:
                    return False
                return True
            if isinstance(callee, ast.Name) and callee.id in VALIDATORS:
                return True
        if isinstance(parent, ast.keyword) and isinstance(self.parents.get(parent), ast.Call):
            call = self.parents[parent]
            assert isinstance(call, ast.Call)
            callee = call.func
            if isinstance(callee, ast.Attribute) and callee.attr in VALIDATORS:
                return True
        return False

    def _add(self, rule_id: str, node: ast.AST, message: str, hint: str) -> None:
        line = getattr(node, "lineno", 1)
        column = getattr(node, "col_offset", 0) + 1
        if is_ignored(self.source, line, rule_id):
            return
        rule = RULES[rule_id]
        self.findings.append(
            Finding(
                rule_id=rule_id,
                severity=rule.default_severity,
                path=self.path,
                line=line,
                column=column,
                message=message,
                hint=hint,
                language="python",
            )
        )


def analyze_python(path: str, source: str) -> list[Finding]:
    if file_is_ignored(source):
        return []
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        return [
            Finding(
                rule_id="PM000",
                severity="error",
                path=path,
                line=exc.lineno or 1,
                column=exc.offset or 1,
                message=f"could not parse Python: {exc.msg}",
                hint="fix the syntax error so Proofmark can analyze the file",
                language="python",
            )
        ]
    return PythonAnalyzer(path, source).analyze(tree)


def classify_annotation(
    node: ast.AST | None,
    typed_dicts: set[str],
    enums: set[str],
    records: set[str],
) -> TypeInfo:
    if node is None:
        return TypeInfo("missing")
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            node = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            return TypeInfo("other", node.value)
    name = _name_of(node)
    if name in ANY_NAMES:
        return TypeInfo("any", name)
    if name in OBJECT_NAMES:
        return TypeInfo("object", name)
    if name == "str":
        return TypeInfo("str", name)
    if name in typed_dicts:
        return TypeInfo("typed_dict", name)
    if name in enums:
        return TypeInfo("enum", name)
    if name in LOOSE_DICT_NAMES:
        return _classify_dict_subscript(node)
    if name in {"Optional", "Union"}:
        return _classify_union(node, typed_dicts, enums, records)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        left = classify_annotation(node.left, typed_dicts, enums, records)
        right = classify_annotation(node.right, typed_dicts, enums, records)
        return _worse(left, right)
    if isinstance(node, ast.Subscript):
        outer = _name_of(node.value)
        if outer in {"Optional", "Union", "Annotated"}:
            return classify_annotation(
                _first_subscript_arg(node), typed_dicts, enums, records
            ) if outer != "Union" else _classify_union(node, typed_dicts, enums, records)
        if outer in LOOSE_DICT_NAMES:
            return _classify_dict_subscript(node)
        if outer in {"Literal"}:
            return TypeInfo("enum", "Literal")
        if outer in records:
            return TypeInfo("record", outer)
    if name in records:
        return TypeInfo("record", name)
    if name:
        return TypeInfo("other", name)
    return TypeInfo("other")


def _classify_dict_subscript(node: ast.AST) -> TypeInfo:
    if not isinstance(node, ast.Subscript):
        return TypeInfo("loose_dict", _name_of(node) or "dict")
    args = _subscript_args(node)
    if len(args) < 2:
        return TypeInfo("loose_dict", "dict")
    value = args[1]
    value_name = _name_of(value)
    if value_name in ANY_NAMES or value_name in OBJECT_NAMES or value is None:
        return TypeInfo("loose_dict", "dict")
    if isinstance(value, ast.Subscript) and _name_of(value.value) in LOOSE_DICT_NAMES:
        nested = _classify_dict_subscript(value)
        if nested.category == "loose_dict":
            return TypeInfo("loose_dict", "dict")
    return TypeInfo("map", "dict", value_category=_value_category(value))


def _classify_union(
    node: ast.AST,
    typed_dicts: set[str],
    enums: set[str],
    records: set[str],
) -> TypeInfo:
    args = _subscript_args(node) if isinstance(node, ast.Subscript) else []
    infos = [
        classify_annotation(arg, typed_dicts, enums, records)
        for arg in args
        if _name_of(arg) != "None"
    ]
    if not infos:
        return TypeInfo("other")
    current = infos[0]
    for info in infos[1:]:
        current = _worse(current, info)
    return current


def _worse(left: TypeInfo, right: TypeInfo) -> TypeInfo:
    rank: dict[str, int] = {
        "any": 6,
        "loose_dict": 5,
        "json": 5,
        "missing": 4,
        "object": 4,
        "str": 2,
        "map": 1,
        "other": 1,
        "record": 0,
        "typed_dict": 0,
        "enum": 0,
    }
    return left if rank.get(left.category, 1) >= rank.get(right.category, 1) else right


def _value_category(node: ast.AST) -> str:
    name = _name_of(node)
    if name in ANY_NAMES:
        return "any"
    if name == "str":
        return "str"
    return "other"


def _all_args(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.arg]:
    args = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
    return args


def _is_public_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef, function_depth: int
) -> bool:
    if function_depth > 0:
        return False
    if node.name.startswith("_") and not (
        node.name.startswith("__") and node.name.endswith("__")
    ):
        return False
    if node.name.startswith("__") and node.name.endswith("__") and node.name != "__init__":
        return False
    return True


def _has_dataclass_decorator(node: ast.ClassDef) -> bool:
    for decorator in node.decorator_list:
        name = _name_of(decorator)
        if name == "dataclass":
            return True
        if isinstance(decorator, ast.Call) and _name_of(decorator.func) == "dataclass":
            return True
    return False


def _is_json_parse(node: ast.Call) -> bool:
    func = node.func
    if isinstance(func, ast.Attribute) and func.attr in JSON_FUNCS:
        return _name_of(func.value) in JSON_MODULES
    if isinstance(func, ast.Name) and func.id in {"loads"}:
        return False
    return False


def _is_cast_any(node: ast.Call) -> bool:
    if _name_of(node.func) != "cast" or not node.args:
        return False
    return _name_of(node.args[0]) in ANY_NAMES


def _string_key(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _dict_has_string_keys(node: ast.Dict) -> bool:
    return any(
        isinstance(key, ast.Constant) and isinstance(key.value, str) for key in node.keys
    )


def _name_of(node: ast.AST | None) -> str:
    if node is None:
        return ""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _name_of(node.value)
    return ""


def _subscript_args(node: ast.Subscript) -> list[ast.AST]:
    slice_node = node.slice
    if isinstance(slice_node, ast.Tuple):
        return list(slice_node.elts)
    return [slice_node]


def _first_subscript_arg(node: ast.Subscript) -> ast.AST:
    args = _subscript_args(node)
    return args[0]
