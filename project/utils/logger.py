import logging
import traceback
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler

_logger = None


def get_log_file_path():
    if getattr(sys, 'frozen', False):
        base_dir = Path(sys.executable).parent
    else:
        base_dir = Path(__file__).parent.parent

    return base_dir / "logs.log"


def setup_logger():
    global _logger

    if _logger is not None:
        return _logger

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()

    logger = logging.getLogger("logs")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = True

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    log_file_path = get_log_file_path()
    file_handler = RotatingFileHandler(
        log_file_path, mode="a", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    _logger = logger
    return logger


def get_logger():
    if _logger is None:
        return setup_logger()
    return _logger


def log_info(message: str):
    get_logger().info(message)


def log_error(message: str):
    get_logger().error(message)


def log_warning(message: str):
    get_logger().warning(message)


def log_debug(message: str):
    get_logger().debug(message)


def log_exception(context: str = ""):
    get_logger().error(f"Ошибка в {context}:\n{traceback.format_exc()}")
