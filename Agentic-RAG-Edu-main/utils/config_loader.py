from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# Module-level cache: config is read from disk exactly once per process.
# Subsequent calls to load_config() return the same dict instance.
_CONFIG_CACHE: dict[str, Any] | None = None


def load_config(config_path: str = "config/settings.yaml") -> dict[str, Any]:
    """Load the project YAML settings file, caching the result in memory.

    The file is read from disk only on the first call.  Every subsequent
    call returns the cached dict without touching the filesystem, which
    is important in Kaggle where repeated I/O adds measurable latency.

    Args:
        config_path: Path to the settings.yaml file, relative to the
            project root or absolute.  Defaults to the standard project
            location ``config/settings.yaml``.

    Returns:
        Nested dict representing the full configuration tree.

    Raises:
        FileNotFoundError: If the resolved path does not exist on disk.
        yaml.YAMLError: If the file content is not valid YAML.
    """
    global _CONFIG_CACHE

    if _CONFIG_CACHE is not None:
        return _CONFIG_CACHE

    resolved = Path(config_path).resolve()
    if not resolved.exists():
        raise FileNotFoundError(
            f"Configuration file not found: {resolved}\n"
            "Ensure settings.yaml is present at the expected path."
        )

    with resolved.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)

    if not isinstance(data, dict):
        raise yaml.YAMLError(
            f"Expected a YAML mapping at the top level, got {type(data).__name__}."
        )

    _CONFIG_CACHE = data
    return _CONFIG_CACHE


def get_nested(config: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """Retrieve a deeply nested value from the configuration dict.

    Traverses the config dict one key at a time.  Returns ``default``
    if any key in the chain is missing rather than raising KeyError,
    which keeps call sites free of repetitive try/except blocks.

    Example::

        model_name = get_nested(config, "embedding", "model_name")
        # Equivalent to: config["embedding"]["model_name"]

        top_k = get_nested(config, "pipeline", "top_k", default=5)

    Args:
        config: Top-level configuration dict returned by ``load_config()``.
        *keys: Sequence of string keys forming the lookup path.
        default: Value to return when any key is absent.  Defaults to None.

    Returns:
        The value found at the nested path, or ``default`` if not found.
    """
    current: Any = config
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key, default)
        if current is default:
            return default
    return current


def reload_config(config_path: str = "config/settings.yaml") -> dict[str, Any]:
    """Force a fresh read of the settings file, bypassing the cache.

    Intended for testing and interactive Kaggle sessions where the
    settings file may be edited without restarting the kernel.

    Args:
        config_path: Path to the settings.yaml file.

    Returns:
        Freshly loaded configuration dict.
    """
    global _CONFIG_CACHE
    _CONFIG_CACHE = None
    return load_config(config_path)
