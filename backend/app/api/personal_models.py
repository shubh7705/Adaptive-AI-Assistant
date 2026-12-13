from datetime import datetime, timezone
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.access import limit_paid_calls
from app.config.settings import settings
from app.database.session import get_db
from app.models.registry import PersonalModel
from app.services.browser_owner import browser_id, owner_digest, remember_browser
from app.providers.model_validator import AvailabilityError, validate_model_active


router = APIRouter()


class KeyInput(BaseModel):
    api_key: SecretStr


class Registration(KeyInput):
    model_config = ConfigDict(str_strip_whitespace=True)
    provider: Literal["google", "groq", "openrouter"]
    name: str = Field(min_length=1, max_length=200)


class ModelView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    provider: str
    status: str
    checked_at: datetime


def cipher():
    try:
        return Fernet(settings.MODEL_KEY_ENCRYPTION_KEY.get_secret_value().encode())
    except (AttributeError, ValueError):
        raise HTTPException(503, "Model credential storage is not configured.") from None


def unlock(model):
    try:
        return cipher().decrypt(model.encrypted_key).decode()
    except InvalidToken:
        raise HTTPException(503, "This credential cannot be opened. Replace its API key.") from None


async def owned_model(db, owner, model_id):
    model = await db.scalar(select(PersonalModel).where(
        PersonalModel.id == model_id, PersonalModel.owner == owner_digest(owner)))
    if model is None:
        raise HTTPException(404, "Saved model not found for this browser.")
    return model




def write_origin(request: Request):
    origin = request.headers.get("origin")
    if not origin and request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Origin required.")
    if origin and origin not in settings.CORS_ORIGINS and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Unrecognized request origin.")


async def validated_key(name, provider, key):
    value = key.get_secret_value().strip()
    if not value or len(value) > 8192:
        raise HTTPException(422, "Enter a valid API key.")
    encrypted = cipher().encrypt(value.encode())
    try:
        await validate_model_active(name, provider, value)
    except AvailabilityError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    return encrypted


@router.get("", response_model=list[ModelView])
async def list_models(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "private, no-store"
    return (await db.scalars(select(PersonalModel).where(
        PersonalModel.owner == owner_digest(browser_id(request))).order_by(PersonalModel.name))).all()


@router.post("", status_code=201, response_model=ModelView, dependencies=[Depends(write_origin), Depends(limit_paid_calls)])
async def add_model(data: Registration, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    owner = browser_id(request)
    digest = owner_digest(owner)
    exists = await db.scalar(select(PersonalModel.id).where(PersonalModel.owner == digest,
        PersonalModel.provider == data.provider, PersonalModel.name == data.name))
    if exists:
        raise HTTPException(409, "This model is already saved.")
    encrypted = await validated_key(data.name, data.provider, data.api_key)
    model = PersonalModel(owner=digest, provider=data.provider, name=data.name, encrypted_key=encrypted,
                          status="Available", checked_at=datetime.now(timezone.utc))
    db.add(model)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "This model is already saved.") from None
    remember_browser(response, request, owner)
    return model


@router.post("/{model_id}/check", response_model=ModelView, dependencies=[Depends(write_origin), Depends(limit_paid_calls)])
async def check(model_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    model = await owned_model(db, browser_id(request), model_id)
    try:
        await validate_model_active(model.name, model.provider, unlock(model))
    except AvailabilityError as exc:
        model.status = "Unavailable" if exc.status in (400, 403) else "Check failed"
        model.checked_at = datetime.now(timezone.utc)
        await db.commit()
        raise HTTPException(exc.status, str(exc)) from None
    model.status = "Available"
    model.checked_at = datetime.now(timezone.utc)
    await db.commit()
    return model


@router.patch("/{model_id}", response_model=ModelView, dependencies=[Depends(write_origin), Depends(limit_paid_calls)])
async def replace_key(model_id: str, data: KeyInput, request: Request, db: AsyncSession = Depends(get_db)):
    model = await owned_model(db, browser_id(request), model_id)
    model.encrypted_key = await validated_key(model.name, model.provider, data.api_key)
    model.status = "Available"
    model.checked_at = datetime.now(timezone.utc)
    await db.commit()
    return model


@router.delete("/{model_id}", status_code=204, dependencies=[Depends(write_origin)])
async def remove(model_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await db.delete(await owned_model(db, browser_id(request), model_id))
    await db.commit()
