import hashlib
from uuid import UUID, uuid4

from fastapi import Request, Response


def browser_id(request: Request) -> str:
    try:
        return UUID(request.cookies.get("chat_owner", "")).hex
    except ValueError:
        return uuid4().hex


def remember_browser(response: Response, request: Request, owner: str) -> None:
    secure = request.url.scheme == "https"
    response.set_cookie("chat_owner", owner, httponly=True, secure=secure,
                        samesite="none" if secure else "lax", max_age=365 * 86400)


def owner_digest(owner: str) -> str:
    return hashlib.sha256(owner.encode()).hexdigest()
