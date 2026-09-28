from typing import Any

from pydantic import BaseModel, ConfigDict


class Envelope[T](BaseModel):
    success: bool = True
    data: T
    meta: dict[str, Any] | None = None


class Message(BaseModel):
    message: str


def ok[T](data: T, meta: dict[str, Any] | None = None) -> Envelope[T]:
    return Envelope[T](data=data, meta=meta)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
