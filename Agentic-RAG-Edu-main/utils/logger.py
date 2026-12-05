from __future__ import annotations

import logging
import sys
from pathlib import Path

# Registry of loggers created during this process.
# Prevents adding duplicate handlers when get_logger() is called
# multiple times with the same name (common in Kaggle cells).
_LOGGER_REGISTRY: dict[str, logging.Logger] = {}

_DEFAULT_FORMAT = "%(asctime)s — %(name)s — %(levelname)s — %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(
    name: str,
    log_file: str | None = None,
    level: int = logging.INFO,
    fmt: str = _DEFAULT_FORMAT,
) -> logging.Logger:
    """Return a configured Logger, creating it only once per name.

    On the first call for a given ``name``, the logger is built with a
    StreamHandler (stdout) and an optional FileHandler, then stored in
    the module registry.  Subsequent calls with the same name return the
    cached instance without adding duplicate handlers.

    This matters in Kaggle notebooks where cells are re-executed and
    naive logger setup accumulates handlers, doubling every log line.

    Args:
        name: Logger name — pass ``__name__`` from the calling module so
            log output shows the full module path.
        log_file: Optional absolute path for a rotating log file.
            The parent directory is created automatically if absent.
            When None, output goes only to stdout.
        level: Logging threshold.  Use ``logging.DEBUG`` during
            development and ``logging.INFO`` in production runs.
        fmt: Log line format string.  Defaults to the project standard:
            ``timestamp — module — level — message``.

    Returns:
        Fully configured :class:`logging.Logger` instance.
    """
    if name in _LOGGER_REGISTRY:
        return _LOGGER_REGISTRY[name]

    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Prevent log records from bubbling up to the root logger,
    # which avoids duplicate output when running inside a Jupyter kernel.
    logger.propagate = False

    formatter = logging.Formatter(fmt=fmt, datefmt=_DATE_FORMAT)

    # --- stdout handler (always present) ---
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    # --- optional file handler ---
    if log_file is not None:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    _LOGGER_REGISTRY[name] = logger
    return logger


def get_logger_from_config(config: dict, module_name: str) -> logging.Logger:
    """Build a logger using settings from the loaded configuration dict.

    Reads ``logging.level``, ``logging.format``, and ``logging.log_file``
    from the config and delegates to ``get_logger()``.  Intended to be
    called once per module after ``load_config()`` has been called.

    Args:
        config: Top-level configuration dict from ``load_config()``.
        module_name: Logger name — pass ``__name__`` from the caller.

    Returns:
        Configured :class:`logging.Logger` instance.
    """
    logging_cfg: dict = config.get("logging", {})

    level_str: str = logging_cfg.get("level", "INFO").upper()
    level: int = getattr(logging, level_str, logging.INFO)

    fmt: str = logging_cfg.get("format", _DEFAULT_FORMAT)
    log_file: str | None = logging_cfg.get("log_file", None)

    return get_logger(name=module_name, log_file=log_file, level=level, fmt=fmt)
