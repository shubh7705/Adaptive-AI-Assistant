from app.config.settings import settings
import json
from app.services.usage import AttemptUsage
from typing import AsyncGenerator
from langchain_core.messages import HumanMessage, AIMessage
from app.memory.redis_store import RedisMemoryStore

from app.providers.provider_client import provider_client

class StreamingService:
    """
    Handles streaming generation of tokens from LLMs back to the FastAPI client.
    """
    def __init__(self, model_name: str, provider: str, *, personal_key=None):
        self.model_name = model_name
        self.provider = provider.lower()
        self.attempts: list[AttemptUsage] = []
        self.memory_store = RedisMemoryStore()
        
        self.personal = personal_key is not None
        self.llm = (provider_client(model_name, provider, api_key=personal_key) if self.personal
                    else self._create_llm(model_name, provider))

    def _create_llm(self, model_name: str, provider: str):
        return provider_client(model_name, provider)

    def find_fallback(self, candidates):
        choices = [(c.get("name"), c.get("provider")) for c in candidates or []]
        choices.append((settings.DEFAULT_MODEL, "google"))
        for name, provider in dict.fromkeys(choices):
            if not name or not provider or (name, provider) == (self.model_name, self.provider):
                continue
            llm = self._create_llm(name, provider)
            if llm is not None:
                return name, provider, llm
        return None

    async def stream_chat(
        self,
        query: str,
        session_id: str = "default_session",
        user_id: str = "default_user",
        fallback_candidates: list = None,
        history: list | None = None,
        prepared_fallback=None,
        image: str | None = None,
    ) -> AsyncGenerator[str, None]:
        """
        Yields tokens as Server-Sent Events (SSE) with conversation memory.
        """
        if history is None:
            history = await self.memory_store.get_history(session_id, user_id=user_id)
        raw_history = history[-6:]

        # 2. Format history into LangChain messages
        messages = []
        for msg in raw_history:
            if msg.get("role") == "user":
                messages.append(HumanMessage(content=msg.get("content", "")))
            elif msg.get("role") == "assistant":
                messages.append(AIMessage(content=msg.get("content", "")))
                
        # 3. Append the current query
        messages.append(HumanMessage(content=[{"type": "text", "text": query},
            {"type": "image_url", "image_url": {"url": image}}] if image else query))
        
        full_response_parts: list[str] = []
        has_emitted_tokens = False
        
        try:
            if self.llm is None:
                raise ValueError("Provider credentials are unavailable.")
            # Yield the model being used
            yield f"data: {json.dumps({'model': self.model_name})}\n\n"
            
            usage = AttemptUsage(self.model_name, self.provider)
            self.attempts.append(usage)
            async for chunk in self.llm.astream(messages):
                usage.observe(chunk)
                content = chunk.text if isinstance(chunk.content, list) else chunk.content
                if content:
                    has_emitted_tokens = True
                    usage.parts.append(content)
                    full_response_parts.append(content)
                    yield f"data: {json.dumps({'token': content})}\n\n"
                    
            full_response = "".join(full_response_parts)
            await self.memory_store.add_message(session_id, {"role": "user", "content": query}, user_id=user_id)
            await self.memory_store.add_message(session_id, {"role": "assistant", "content": full_response}, user_id=user_id)
            
            yield "data: [DONE]\n\n"
        except Exception as e:
            if self.personal:
                yield f"data: {json.dumps({'error': 'This saved model could not finish your request. Check its availability on the Models page.'})}\n\n"
                yield "data: [DONE]\n\n"
                return
            from app.config.logger import logger
            logger.error(f"Primary model {self.model_name} failed: {type(e).__name__}. Executing fallback routing...")
            
            try:
                fallback = None if image else prepared_fallback or self.find_fallback(fallback_candidates)
                if fallback is None:
                    raise ValueError("No fallback provider is available.")
                fallback_model_name, fallback_provider, fallback_llm = fallback
                yield f"data: {json.dumps({'fallback': True, 'model': fallback_model_name, 'provider': fallback_provider})}\n\n"

                # If partial output was already emitted to the user, add a clear separator to avoid token mixing
                if has_emitted_tokens:
                    separator = "\n\n*[Connection interrupted. Resuming with fallback model...]*\n\n"
                    full_response_parts.append(separator)
                    yield f"data: {json.dumps({'token': separator})}\n\n"

                fallback_parts: list[str] = []
                usage = AttemptUsage(fallback_model_name, fallback_provider)
                self.attempts.append(usage)
                async for chunk in fallback_llm.astream(messages):
                    usage.observe(chunk)
                    content = chunk.text if isinstance(chunk.content, list) else chunk.content
                    if content:
                        usage.parts.append(content)
                        fallback_parts.append(content)
                        yield f"data: {json.dumps({'token': content})}\n\n"
                
                total_response = "".join(full_response_parts) + "".join(fallback_parts)
                await self.memory_store.add_message(session_id, {"role": "user", "content": query}, user_id=user_id)
                await self.memory_store.add_message(session_id, {"role": "assistant", "content": total_response}, user_id=user_id)
                
                yield "data: [DONE]\n\n"
            except Exception as fallback_e:
                logger.error(f"Fallback routing failed: {type(fallback_e).__name__}")
                yield f"data: {json.dumps({'error': 'No model could complete the request. Check provider credentials and availability.'})}\n\n"
                yield "data: [DONE]\n\n"
