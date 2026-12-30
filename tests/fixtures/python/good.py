from dataclasses import dataclass
from enum import Enum
from typing import Literal, TypedDict


class Status(Enum):
    PENDING = "pending"
    READY = "ready"


class UserPayload(TypedDict):
    name: str
    age: int


@dataclass
class User:
    name: str
    age: int
    status: Status


def save_user(payload: UserPayload) -> None:
    name = payload["name"]
    print(name)


def load_user(raw: str) -> User:
    payload = UserPayload(name="Ada", age=36)
    return User(name=payload["name"], age=payload["age"], status=Status.READY)


def create_user(name: str, age: int) -> User:
    return User(name=name, age=age, status=Status.PENDING)


def set_status(status: Literal["pending", "ready"]) -> None:
    print(status)


def count_names(counts: dict[str, int], key: str) -> int:
    return counts.get(key, 0)
