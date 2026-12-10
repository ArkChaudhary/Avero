import logging

from core.logging_config import setup_logging
from config.settings import settings


def main() -> None:
    setup_logging()

    logger = logging.getLogger("avero")

    try:
        logger.info("%s starting...", settings.app_name)
        logger.info("Environment: %s", settings.environment)

        # Application initialization will go here.

        logger.info("%s initialized successfully.", settings.app_name)

    except Exception:
        logger.exception("Application initialization failed.")
        raise


if __name__ == "__main__":
    main()