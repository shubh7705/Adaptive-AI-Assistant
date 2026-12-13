"""Public SSE protocol. Validate every frame at the HTTP boundary."""

import json
from typing import Literal
from pydantic import BaseModel


class Meta(BaseModel):
    type: Literal["meta"] = "meta"
    model: str
    cache_hit: bool | None = None
    match_type: str | None = None
    similarity: float | None = None


class Token(BaseModel):
    type: Literal["token"] = "token"
    token: str


class Fallback(BaseModel):
    type: Literal["fallback"] = "fallback"
    fallback: Literal[True] = True
    model: str
    provider: str


class Error(BaseModel):
    type: Literal["error"] = "error"
    error: str


class Done(BaseModel):
    type: Literal["done"] = "done"


ChatEvent = Meta | Token | Fallback | Error | Done


def encode(event: ChatEvent):
    return "data: " + json.dumps(event.model_dump(exclude_none=True)) + "\n\n"


async def frames(events):
    try:
        async for raw in events:
            data = raw.removeprefix("data: ").strip()
            if data == "[DONE]":
                continue
            payload = json.loads(data)
            kind = next(
                (
                    cls
                    for key, cls in (
                        ("token", Token),
                        ("error", Error),
                        ("fallback", Fallback),
                    )
                    if key in payload
                ),
                Meta,
            )
            yield encode(kind.model_validate(payload))
    except Exception:
        yield encode(Error(error="The stream was interrupted."))
    yield encode(Done())
