"""Entry point: python -m app.server (validates config first, so a bad value fails clearly)."""
import os
import sys

import uvicorn

from .config import ConfigError, load_settings
from .main import create_app
from .observability import setup_logging


def main():
    setup_logging(os.environ.get("LOG_LEVEL", "INFO"))
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        sys.exit(78)  # EX_CONFIG
    uvicorn.run(
        create_app(settings),
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8000")),
        log_config=None,
        access_log=False,  # observability.RequestMiddleware logs requests, with their ID
    )


if __name__ == "__main__":
    main()
