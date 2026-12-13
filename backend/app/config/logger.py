import logging
import sys
from loguru import logger
from app.config.settings import settings


class Intercept(logging.Handler):
    def emit(self, record):
        logger.log(
            record.levelname
            if record.levelname in {"INFO", "DEBUG", "WARNING", "ERROR", "CRITICAL"}
            else record.levelno,
            record.getMessage(),
        )


def redact(record):
    for name in type(settings).model_fields:
        if name.endswith("_API_KEY"):
            key = getattr(settings, name)
            if key:
                record["message"] = record["message"].replace(
                    key.get_secret_value(), "[REDACTED]"
                )


def setup_logging():
    logger.remove()
    logger.configure(patcher=redact)
    options = dict(
        serialize=settings.ENVIRONMENT != "development", diagnose=False, backtrace=False
    )
    logger.add(sys.stdout, level="DEBUG" if settings.DEBUG else "INFO", **options)
    logger.add(
        "logs/adaptivechat.log",
        rotation="10 MB",
        retention="10 days",
        compression="zip",
        **options,
    )
    logging.basicConfig(handlers=[Intercept()], level=logging.INFO, force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        log = logging.getLogger(name)
        log.handlers.clear()
        log.propagate = True
    for name in ("httpx", "httpcore", "openai", "google.genai"):
        logging.getLogger(name).setLevel(logging.WARNING)
