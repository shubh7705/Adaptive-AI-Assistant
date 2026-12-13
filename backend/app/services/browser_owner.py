import hashlib
from uuid import UUID, uuid4

from fastapi import Request, Response


import hmac
from app.config.settings import settings


def signed(owner):
    signature = hmac.digest(settings.COOKIE_SECRET.get_secret_value().encode(), owner.encode(), "sha256")
    return owner + "." + signature.hex()


def browser_id(request: Request) -> str:
    cookie = request.cookies.get("chat_owner", "")
    try:
        owner = UUID(cookie.partition(".")[0]).hex
        if hmac.compare_digest(cookie.encode(), signed(owner).encode()):
            return owner
    except ValueError:
        pass
    return uuid4().hex


def remember_browser(response: Response, request: Request, owner: str) -> None:
    secure = request.url.scheme == "https"
    response.set_cookie("chat_owner", signed(owner), httponly=True, secure=secure,
                        samesite="none" if secure else "lax", max_age=365 * 86400)


def owner_digest(owner: str) -> str:
    return hashlib.sha256(owner.encode()).hexdigest()
