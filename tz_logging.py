import logging
from typing import Optional

LOG_FILE = "tz_debug.log"

# Configure basic logging for the engine
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_FILE, encoding="utf-8")
    ],
)

logger = logging.getLogger("terminal_zone")


def log_exception(context: str = "", exc: Optional[BaseException] = None) -> None:
    """Convenience wrapper to consistently log exceptions.

    Do not re-raise — this function is intended for use in existing
    except blocks that previously swallowed errors.
    """
    if exc is not None:
        logger.exception("%s - %s", context, exc)
    else:
        logger.exception("%s", context)


def debug(msg: str, *args, **kwargs) -> None:
    logger.debug(msg, *args, **kwargs)


def info(msg: str, *args, **kwargs) -> None:
    logger.info(msg, *args, **kwargs)


def warn(msg: str, *args, **kwargs) -> None:
    logger.warning(msg, *args, **kwargs)


def error(msg: str, *args, **kwargs) -> None:
    logger.error(msg, *args, **kwargs)
