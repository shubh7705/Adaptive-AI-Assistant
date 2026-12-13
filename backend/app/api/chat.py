import base64
from app.schemas.events import ChatEvent
from typing import Optional
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.routing.model_selector import ModelSelectionAgent
from app.agents.routing.cost_optimizer import CostOptimizationAgent
from app.api.personal_models import write_origin
from app.database.session import get_db
from app.services.access import limit_paid_calls
from app.services.chat_orchestrator import ChatOrchestrator


def orchestrator(
    request: Request,
    selector: ModelSelectionAgent = Depends(),
    cost: CostOptimizationAgent = Depends(),
):
    return ChatOrchestrator(
        request.app.state.intent, request.app.state.cache, selector, cost
    )


router = APIRouter()


class ChatRequest(BaseModel):
    query: str = Field(
        ..., min_length=1, max_length=10000, description="The user query"
    )
    session_id: str = Field(
        default="default_session",
        min_length=1,
        max_length=200,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$",
        description="Session identifier",
    )
    manual_model_id: Optional[str] = None
    image: str | None = Field(None, max_length=7000000)

    @field_validator("image")
    @classmethod
    def validate_image(cls, value):
        if value is None:
            return None
        header, _, data = value.partition(",")
        signature = {
            "data:image/jpeg;base64": bytes.fromhex("ffd8ff"),
            "data:image/png;base64": bytes.fromhex("89504e470d0a1a0a"),
        }.get(header)
        if not signature or not base64.b64decode(data, validate=True).startswith(
            signature
        ):
            raise ValueError("Expected a JPEG or PNG attachment")
        return value


@router.post(
    response_model=None,
    responses={
        200: {
            "description": "SSE data frames. JSON meta, token, fallback, error, then done.",
            "model": ChatEvent,
            "content": {"text/event-stream": {}},
        }
    },
    path="/stream",
    dependencies=[Depends(write_origin), Depends(limit_paid_calls)],
)
async def stream_chat_endpoint(
    request: ChatRequest,
    http_request: Request,
    db: AsyncSession = Depends(get_db),
    service: ChatOrchestrator = Depends(orchestrator),
):
    return await service.stream(request, http_request, db)
