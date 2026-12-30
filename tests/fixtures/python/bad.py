import json
from typing import Any, Dict, cast


def save_user(payload: Dict[str, Any]) -> Any:
    payload["name"] = payload["name"]
    return payload


def load_user(raw: str):
    data = json.loads(raw)
    return data["id"]


def create_user(name, age):
    return {"name": name, "age": age}


def set_status(status: str) -> None:
    current = status
    print(current)


def widen(value: object) -> object:
    return cast(Any, value)


def emit(event: str, **kwargs):
    print(event, kwargs)
