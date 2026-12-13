import asyncio

from app.providers.provider_client import provider_client


class AvailabilityError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


async def validate_model_active(model_name: str, provider: str, api_key=None) -> bool:
    try:
        client = provider_client(model_name, provider, api_key=api_key, probe=True)
        if client is None:
            raise AvailabilityError(400, "No provider key is configured.")
        reply = await asyncio.wait_for(client.ainvoke("Reply OK."), timeout=20)
        if not reply.content:
            raise AvailabilityError(502, "The model returned an empty response.")
    except AvailabilityError:
        raise
    except Exception as exc:
        status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
        if status in (401, 403):
            raise AvailabilityError(403, "The provider rejected the key or denied model access.") from None
        if status in (400, 404):
            raise AvailabilityError(400, "Check the model ID and the API key for this provider.") from None
        if status == 429:
            raise AvailabilityError(429, "Provider quota or rate limit reached. Try again later.") from None
        if isinstance(exc, TimeoutError):
            raise AvailabilityError(504, "The availability check timed out.") from None
        raise AvailabilityError(502, "The provider could not complete the availability check.") from None
    return True
