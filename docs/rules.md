# Proofmark rules

Each rule has an id, a default severity, a rationale, and a bad and good example.
Severities can be changed in `proofmark.toml` to `error`, `warning`, `info`, or `off`.

## PM001 string-key-record-access

Default severity: error

String-keyed access used as an untyped record field.

Agents often treat dicts and objects as bags of fields. A record type makes the field set explicit.

Bad:

```python
data["name"] = value
```

Good:

```python
user.name = value  # user: User
```

## PM002 untyped-dict-boundary

Default severity: error

Untyped dictionary or map passed across a function boundary.

A parameter or return typed as `dict`, `Mapping`, `Record`, or a map of `Any` moves an unknown shape into another function.

Bad:

```python
def save(payload: dict[str, Any]) -> None: ...
```

Good:

```python
def save(payload: UserPayload) -> None: ...
```

## PM003 any-or-untyped

Default severity: error

`Any`, `any`, `dynamic`, or an equivalent escape hatch in a typed position.

Bad:

```python
def load(raw: Any) -> Any: ...
```

Good:

```python
def load(raw: UserPayload) -> User: ...
```

## PM004 missing-public-annotations

Default severity: error

Public function is missing parameter or return annotations.

Bad:

```python
def create_user(name, age): ...
```

Good:

```python
def create_user(name: str, age: int) -> User: ...
```

## PM005 stringly-status

Default severity: warning

Status, kind, or mode field typed as a bare string.

Bad:

```python
status: str = "pending"
```

Good:

```python
status: Literal["pending", "ready"] = "pending"
```

## PM006 unvalidated-json

Default severity: error

JSON parsed into an untyped structure without validation.

Bad:

```python
data = json.loads(raw)
```

Good:

```python
data = UserPayload.model_validate_json(raw)
```

## PM007 dict-literal-record

Default severity: warning

Dict or object literal returned as an untyped record.

Bad:

```python
return {"id": user_id, "name": name}
```

Good:

```python
return User(id=user_id, name=name)
```

## PM008 type-erasing-cast

Default severity: error

Cast or assertion that erases a value to `Any` or `any`.

Bad:

```python
payload = cast(Any, raw)
```

Good:

```python
payload = UserPayload.model_validate(raw)
```

## PM009 untyped-variadic

Default severity: warning

Untyped `*args`, `**kwargs`, or rest parameters on a public function.

Bad:

```python
def emit(event: str, **kwargs): ...
```

Good:

```python
def emit(event: str, payload: EventPayload) -> None: ...
```

## PM010 open-index-signature

Default severity: error

Open index signature or map of `any` used as a record type.

Bad:

```typescript
type Payload = Record<string, any>
```

Good:

```typescript
type Payload = { id: string; name: string }
```
