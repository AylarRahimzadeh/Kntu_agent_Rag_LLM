"""Small, explicit metadata-filter evaluator for the BM25 side.

ChromaDB applies ``where`` filters inside the vector query.  BM25 has no
metadata engine, so the hybrid retriever must apply the *same* predicate to
candidate chunks in Python.  Supporting the full Chroma query language here
would be a maintenance trap; this module implements only the operators the
Phase-3 degree/status filter actually uses and fails loudly on anything else.

Supported forms::

    {"status": "current"}
    {"degree_primary": {"$in": ["master"]}}
    {"degree_all": True}
    {"$and": [ ... ]}
    {"$or":  [ ... ]}

Also supported (cheap additions used by admin/debug callers):
``$eq``, ``$ne``, ``$in``, ``$nin``, ``$gte``, ``$lte``, ``$gt``, ``$lt``,
``$contains`` and ``$exists``.
"""

from __future__ import annotations

from typing import Any


_MISSING = object()


def _value(metadata: dict[str, Any], field: str) -> Any:
    return metadata.get(field, _MISSING)


def _compare(value: Any, operator: str, expected: Any) -> bool:
    if operator == "$eq":
        return value == expected
    if operator == "$ne":
        return value != expected
    if operator == "$in":
        return value in expected
    if operator == "$nin":
        return value not in expected
    if operator == "$gte":
        return value is not _MISSING and value >= expected
    if operator == "$lte":
        return value is not _MISSING and value <= expected
    if operator == "$gt":
        return value is not _MISSING and value > expected
    if operator == "$lt":
        return value is not _MISSING and value < expected
    if operator == "$contains":
        return value is not _MISSING and expected in value
    if operator == "$exists":
        return (value is not _MISSING) is bool(expected)
    raise ValueError(f"unsupported metadata operator: {operator}")


def matches(metadata: dict[str, Any] | None, where: dict[str, Any] | None) -> bool:
    """Return True when ``metadata`` satisfies the Chroma-style ``where`` dict."""
    if not where:
        return True
    if not isinstance(where, dict):
        raise TypeError("metadata filter must be a dict")

    for key, condition in where.items():
        if key == "$and":
            if not isinstance(condition, (list, tuple)):
                raise TypeError("$and expects a list")
            if not all(matches(metadata, item) for item in condition):
                return False
            continue
        if key == "$or":
            if not isinstance(condition, (list, tuple)):
                raise TypeError("$or expects a list")
            if not any(matches(metadata, item) for item in condition):
                return False
            continue
        if key.startswith("$"):
            raise ValueError(f"unsupported top-level metadata operator: {key}")

        value = _value(metadata or {}, key)
        if isinstance(condition, dict):
            for operator, expected in condition.items():
                if value is _MISSING:
                    # $ne / $nin are true for missing fields; $exists handles
                    # its own missing-field semantics; everything else is false.
                    if operator in ("$ne", "$nin"):
                        continue
                    if operator == "$exists":
                        if not _compare(value, operator, expected):
                            return False
                        continue
                    return False
                if not _compare(value, operator, expected):
                    return False
        else:
            if value is _MISSING or value != condition:
                return False

    return True
