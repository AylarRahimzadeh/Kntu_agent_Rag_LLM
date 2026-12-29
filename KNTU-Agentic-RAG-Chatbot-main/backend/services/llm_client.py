# -*- coding: utf-8 -*-
"""Shared transport for LM Studio / OpenAI-compatible chat completions.

Every live LLM call in the backend goes through this module so request
headers, payload shape, retry-on-HTTP-status policy and streaming parsing
have a single implementation:

  * ``generation_service`` (stable citation path)
  * ``agentic_v2.pipeline`` (evidence-first policy path)
  * ``agentic_v2.evidence`` (C1 evidence-sufficiency classifier)
  * ``agentic_v2.citation_verifier`` (C2 claim/source verifier)

Call-site behaviour is preserved through explicit per-call options:
``timeout`` (defaults to ``config.LMSTUDIO_TIMEOUT``), ``retries`` (retry only
on non-200 HTTP status, with ``retry_backoff`` seconds sleep), ``api_key``
(``None`` = use ``config.LMSTUDIO_API_KEY``; empty string = no auth header),
``strip``, ``require_choices`` and ``base_url``/``model`` overrides.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

import config

DEFAULT_RETRY_BACKOFF = 1.0


class LLMUnavailable(RuntimeError):
    """The local/remote chat-completions endpoint could not answer."""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        reason: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.reason = reason


def _base_url(base_url: Optional[str] = None) -> str:
    value = config.LMSTUDIO_BASE_URL if base_url is None else base_url
    return str(value or "").rstrip("/")


def chat_url(base_url: Optional[str] = None) -> str:
    return _base_url(base_url) + "/chat/completions"


def _resolve_timeout(timeout: Optional[float]) -> float:
    value = config.LMSTUDIO_TIMEOUT if timeout is None else timeout
    return float(value)


def _normalize_usage(raw: Any) -> Optional[Dict[str, int]]:
    """Keep the integer token counts from an OpenAI-compatible usage block."""
    if not isinstance(raw, dict):
        return None
    result: Dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = raw.get(key)
        if value is None:
            continue
        try:
            result[key] = int(value)
        except (TypeError, ValueError):
            continue
    return result or None


def _record_usage(finish_state: Optional[Dict[str, Any]], raw: Any) -> None:
    if finish_state is None:
        return
    usage = _normalize_usage(raw)
    if usage is not None:
        finish_state["usage"] = usage


def headers(*, api_key: Optional[str] = None) -> Dict[str, str]:
    """Request headers shared by every LLM call.

    ``ngrok-skip-browser-warning`` is harmless for a local LM Studio server
    but essential when the endpoint is a free-ngrok tunnel: otherwise ngrok
    injects an HTML interstitial that breaks the JSON/SSE parse.  A bearer
    token is added when the generation server was started with ``--api_key``.
    """
    key = getattr(config, "LMSTUDIO_API_KEY", "") if api_key is None else api_key
    result = {
        "Content-Type": "application/json",
        "ngrok-skip-browser-warning": "true",
    }
    if key:
        result["Authorization"] = "Bearer {}".format(key)
    return result


def build_payload(
    messages: List[Dict[str, str]],
    *,
    model: Optional[str] = None,
    temperature: float,
    max_tokens: int,
    stream: bool,
) -> Dict[str, Any]:
    resolved_model = getattr(config, "LMSTUDIO_MODEL", "") if model is None else model
    payload = {
        "model": resolved_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": stream,
    }
    reasoning_effort = str(getattr(config, "LLM_REASONING_EFFORT", "") or "").strip()
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    return payload


async def chat(
    messages: List[Dict[str, str]],
    *,
    temperature: float,
    max_tokens: int,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    timeout: Optional[float] = None,
    retries: int = 0,
    retry_backoff: float = DEFAULT_RETRY_BACKOFF,
    finish_state: Optional[Dict[str, Any]] = None,
    strip: bool = False,
    require_choices: bool = False,
) -> str:
    """One non-streaming chat completion; returns the assistant content."""
    url = chat_url(base_url)
    request_headers = headers(api_key=api_key)
    payload = build_payload(
        messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=False,
    )
    resolved_timeout = _resolve_timeout(timeout)
    attempts = max(1, int(retries) + 1)

    for attempt in range(attempts):
        try:
            async with httpx.AsyncClient(timeout=resolved_timeout) as client:
                response = await client.post(
                    url, json=payload, headers=request_headers
                )
            status = int(getattr(response, "status_code", 200))
            if status != 200:
                raise LLMUnavailable(
                    "LM Studio returned HTTP {}".format(status), status_code=status
                )
            try:
                data = response.json()
            except ValueError as exc:
                raise LLMUnavailable(
                    "LM Studio returned invalid JSON: {}".format(exc)
                ) from exc
            if isinstance(data, dict):
                _record_usage(finish_state, data.get("usage"))
            break
        except LLMUnavailable as exc:
            if exc.status_code is not None and attempt + 1 < attempts:
                if retry_backoff > 0:
                    await asyncio.sleep(retry_backoff)
                continue
            raise
        except httpx.HTTPError as exc:
            raise LLMUnavailable("LM Studio unreachable: {}".format(exc)) from exc

    choices = data.get("choices") if isinstance(data, dict) else None
    choices = choices or []
    if not choices:
        if require_choices:
            raise LLMUnavailable("LM Studio returned no choices")
        return ""
    choice = choices[0] or {}
    if finish_state is not None:
        finish_state["finish_reason"] = choice.get("finish_reason")
    content = (choice.get("message") or {}).get("content") or ""
    text = str(content)
    return text.strip() if strip else text


async def _stream_chat_raw(
    messages: List[Dict[str, str]],
    *,
    temperature: float,
    max_tokens: int,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    timeout: Optional[float] = None,
    finish_state: Optional[Dict[str, Any]] = None,
) -> AsyncIterator[str]:
    url = chat_url(base_url)
    request_headers = headers(api_key=api_key)
    payload = build_payload(
        messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
    )
    resolved_timeout = _resolve_timeout(timeout)
    try:
        async with httpx.AsyncClient(timeout=resolved_timeout) as client:
            async with client.stream(
                "POST", url, json=payload, headers=request_headers
            ) as resp:
                if resp.status_code != 200:
                    try:
                        await resp.aread()
                    except Exception:  # noqa: BLE001 — best-effort close
                        pass
                    raise LLMUnavailable(
                        "LM Studio returned HTTP {}".format(resp.status_code),
                        status_code=resp.status_code,
                    )
                async for line in resp.aiter_lines():
                    line = line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[len("data:"):].strip()
                    if data == "[DONE]":
                        return
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    if isinstance(obj, dict):
                        _record_usage(finish_state, obj.get("usage"))
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0] or {}
                    finish_reason = choice.get("finish_reason")
                    if finish_reason and finish_state is not None:
                        finish_state["finish_reason"] = finish_reason
                    # Only take visible content; ignore reasoning_content a
                    # thinking model might emit (the chosen model is thinking-off).
                    token = (choice.get("delta") or {}).get("content")
                    if token:
                        yield token
    except httpx.HTTPError as exc:
        raise LLMUnavailable("LM Studio unreachable: {}".format(exc)) from exc


async def stream_chat(
    messages: List[Dict[str, str]],
    *,
    temperature: float,
    max_tokens: int,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    timeout: Optional[float] = None,
    finish_state: Optional[Dict[str, Any]] = None,
    first_token_timeout: Optional[float] = None,
) -> AsyncIterator[str]:
    """Stream content fragments from the chat-completions endpoint.

    Raises :class:`LLMUnavailable` on connection failure or a non-200 status
    (attempted before the first token so callers can fall back cleanly).
    ``first_token_timeout`` bounds the wait for the FIRST visible token
    (including connect + response headers) separately from the overall read
    timeout, so a hung stream cannot sit for ``LMSTUDIO_TIMEOUT`` seconds.
    ``None`` reads ``config.LLM_FIRST_TOKEN_TIMEOUT_SECONDS``; 0 disables it.
    """
    resolved_first = (
        float(getattr(config, "LLM_FIRST_TOKEN_TIMEOUT_SECONDS", 0.0))
        if first_token_timeout is None
        else float(first_token_timeout)
    )
    inner = _stream_chat_raw(
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        model=model,
        base_url=base_url,
        api_key=api_key,
        timeout=timeout,
        finish_state=finish_state,
    )
    try:
        if resolved_first <= 0:
            async for token in inner:
                yield token
            return
        try:
            first = await asyncio.wait_for(
                inner.__anext__(), timeout=resolved_first
            )
        except StopAsyncIteration:
            return
        except asyncio.TimeoutError as exc:
            raise LLMUnavailable(
                "LLM first token timed out after {:.1f}s".format(resolved_first),
                reason="first_token_timeout",
            ) from exc
        yield first
        async for token in inner:
            yield token
    finally:
        try:
            await inner.aclose()
        except Exception:  # noqa: BLE001 — best-effort generator cleanup
            pass


__all__ = [
    "DEFAULT_RETRY_BACKOFF",
    "LLMUnavailable",
    "build_payload",
    "chat",
    "chat_url",
    "headers",
    "stream_chat",
]
