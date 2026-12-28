"""Gemini token usage extraction and measurement utilities."""

import os
from typing import Any, Dict

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

DEFAULT_TOKEN_MODEL = "gemini-3.5-flash-lite"


def _safe_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def extract_usage_metadata(response: Any, model_name: str | None = None) -> Dict[str, Any]:
    """Extract prompt, response, and total token counts from a google-genai response."""
    usage = getattr(response, "usage_metadata", None)
    model = model_name or getattr(response, "model_version", None) or DEFAULT_TOKEN_MODEL

    if usage is None:
        return {
            "model": model,
            "prompt_tokens": 0,
            "response_tokens": 0,
            "thoughts_tokens": 0,
            "total_tokens": 0,
            "source": "unavailable",
        }

    prompt_tokens = _safe_int(getattr(usage, "prompt_token_count", 0))
    response_tokens = _safe_int(getattr(usage, "candidates_token_count", 0))
    thoughts_tokens = _safe_int(getattr(usage, "thoughts_token_count", 0))
    total_tokens = _safe_int(getattr(usage, "total_token_count", 0))
    if total_tokens == 0:
        total_tokens = prompt_tokens + response_tokens + thoughts_tokens

    return {
        "model": model,
        "prompt_tokens": prompt_tokens,
        "response_tokens": response_tokens,
        "thoughts_tokens": thoughts_tokens,
        "total_tokens": total_tokens,
        "source": "gemini_usage_metadata",
    }


def extract_langchain_usage(result: Dict[str, Any], model_name: str | None = None) -> Dict[str, Any]:
    """Extract summed token usage across LangChain messages in an agent result."""
    messages = result.get("messages", []) if isinstance(result, dict) else []
    prompt_tokens = 0
    response_tokens = 0
    total_tokens = 0
    found = False

    for msg in messages:
        usage_meta = getattr(msg, "usage_metadata", None)
        if isinstance(usage_meta, dict) and usage_meta:
            found = True
            prompt_tokens += _safe_int(usage_meta.get("input_tokens"))
            response_tokens += _safe_int(usage_meta.get("output_tokens"))
            total_tokens += _safe_int(usage_meta.get("total_tokens"))
            continue

        resp_meta = getattr(msg, "response_metadata", None)
        if isinstance(resp_meta, dict):
            raw_usage = resp_meta.get("usage_metadata") or {}
            if isinstance(raw_usage, dict) and raw_usage:
                found = True
                prompt_tokens += _safe_int(raw_usage.get("prompt_token_count"))
                response_tokens += _safe_int(raw_usage.get("candidates_token_count"))
                total_tokens += _safe_int(raw_usage.get("total_token_count"))

    if found and total_tokens == 0:
        total_tokens = prompt_tokens + response_tokens

    return {
        "model": model_name or DEFAULT_TOKEN_MODEL,
        "prompt_tokens": prompt_tokens,
        "response_tokens": response_tokens,
        "thoughts_tokens": 0,
        "total_tokens": total_tokens,
        "source": "langchain_usage_metadata" if found else "unavailable",
    }


def count_gemini_tokens(
    prompt_text: str,
    response_text: str,
    model_name: str | None = None,
) -> Dict[str, Any]:
    """Measure prompt and response token counts using Gemini's count_tokens API."""
    model = model_name or os.getenv("GEMINI_MODEL") or DEFAULT_TOKEN_MODEL
    if model in ("gemini-3.8-flash", "gemini-3.7-flash", "local-feasibility-v1"):
        model = DEFAULT_TOKEN_MODEL

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    prompt_str = str(prompt_text or "")
    response_str = str(response_text or "")

    if api_key:
        try:
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    retry_options=types.HttpRetryOptions(attempts=1),
                    timeout=10000,
                ),
            )
            p_res = client.models.count_tokens(model=model, contents=prompt_str)
            r_res = client.models.count_tokens(model=model, contents=response_str)
            prompt_tokens = _safe_int(getattr(p_res, "total_tokens", 0))
            response_tokens = _safe_int(getattr(r_res, "total_tokens", 0))
            return {
                "model": model,
                "prompt_tokens": prompt_tokens,
                "response_tokens": response_tokens,
                "thoughts_tokens": 0,
                "total_tokens": prompt_tokens + response_tokens,
                "source": "gemini_count_tokens",
            }
        except Exception:
            pass

    # Deterministic ~4 chars/token fallback if offline or API unavailable
    prompt_est = max(1, (len(prompt_str) + 3) // 4) if prompt_str else 0
    response_est = max(1, (len(response_str) + 3) // 4) if response_str else 0
    return {
        "model": model,
        "prompt_tokens": prompt_est,
        "response_tokens": response_est,
        "thoughts_tokens": 0,
        "total_tokens": prompt_est + response_est,
        "source": "estimated_fallback",
    }


def merge_token_usage(*usages: Dict[str, Any] | None) -> Dict[str, Any]:
    """Combine multiple token usage records from multi-step agent pipelines."""
    prompt_tokens = 0
    response_tokens = 0
    thoughts_tokens = 0
    total_tokens = 0
    model = DEFAULT_TOKEN_MODEL
    sources = []

    for item in usages:
        if not isinstance(item, dict) or not item:
            continue
        if item.get("model"):
            model = item["model"]
        prompt_tokens += _safe_int(item.get("prompt_tokens"))
        response_tokens += _safe_int(item.get("response_tokens"))
        thoughts_tokens += _safe_int(item.get("thoughts_tokens"))
        total_tokens += _safe_int(item.get("total_tokens"))
        if item.get("source"):
            sources.append(item["source"])

    if total_tokens == 0:
        total_tokens = prompt_tokens + response_tokens + thoughts_tokens

    return {
        "model": model,
        "prompt_tokens": prompt_tokens,
        "response_tokens": response_tokens,
        "thoughts_tokens": thoughts_tokens,
        "total_tokens": total_tokens,
        "source": "+".join(dict.fromkeys(sources)) if sources else "unavailable",
    }


def log_token_usage(
    db: Any,
    *,
    user_id: int,
    role: str,
    feature_name: str,
    token_usage: Dict[str, Any] | None,
    prompt_preview: str = "",
    project_id: int | None = None,
) -> Dict[str, Any] | None:
    """Persist a per-prompt token audit entry into TokenUsageLog without raising on DB errors."""
    if not db or not user_id or not isinstance(token_usage, dict):
        return None
    prompt_tokens = _safe_int(token_usage.get("prompt_tokens"))
    response_tokens = _safe_int(token_usage.get("response_tokens"))
    thoughts_tokens = _safe_int(token_usage.get("thoughts_tokens"))
    total_tokens = _safe_int(token_usage.get("total_tokens")) or (
        prompt_tokens + response_tokens + thoughts_tokens
    )
    if total_tokens <= 0 and prompt_tokens <= 0 and response_tokens <= 0:
        return None

    from models import TokenUsageLog

    preview = " ".join(str(prompt_preview or "").split())[:235]
    entry = TokenUsageLog(
        user_id=user_id,
        role=role or "student",
        project_id=project_id,
        feature_name=feature_name,
        prompt_preview=preview,
        model=str(token_usage.get("model") or DEFAULT_TOKEN_MODEL)[:80],
        prompt_tokens=prompt_tokens,
        response_tokens=response_tokens,
        thoughts_tokens=thoughts_tokens,
        total_tokens=total_tokens,
        source=str(token_usage.get("source") or "gemini_usage_metadata")[:50],
    )
    db.add(entry)
    return entry.to_dict()
