from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from app.config.settings import settings


def provider_client(name: str, provider: str, *, api_key=None, probe=False):
    defaults = {"google": settings.GOOGLE_API_KEY, "groq": settings.GROQ_API_KEY,
                "openrouter": settings.OPENROUTER_API_KEY}
    key = defaults.get(provider) if api_key is None else api_key
    if not key:
        return None
    if hasattr(key, "get_secret_value"):
        key = key.get_secret_value()
    options = {"streaming": not probe, "cache": False}
    if probe:
        options.update(max_tokens=16, max_retries=0, timeout=15)
    if provider == "google":
        return ChatGoogleGenerativeAI(model=name, api_key=key, **options)
    urls = {"groq": "https://api.groq.com/openai/v1", "openrouter": "https://openrouter.ai/api/v1"}
    if provider == "openrouter" and not probe:
        options["max_tokens"] = 2000
    if not probe:
        options["stream_usage"] = True
    return ChatOpenAI(model=name, api_key=key, base_url=urls[provider], **options)
