"""Thin Anthropic SDK wrapper shared by the batch news-analysis job and the
live dashboard Q&A page. Keeps client construction, the cached system prompt
block, and structured-output parsing in one place."""

import os
from functools import lru_cache

from anthropic import Anthropic
from dotenv import load_dotenv

from analysis.prompts import SYSTEM_PROMPT
from analysis.schemas import NewsAnalysisResult
from config.loader import load_llm_settings

load_dotenv()


def api_key_configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


@lru_cache(maxsize=1)
def get_client() -> Anthropic:
    if not api_key_configured():
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key "
            "from https://console.anthropic.com before using the analysis layer."
        )
    return Anthropic()


def analyze_news(user_prompt: str, model: str | None = None) -> tuple[NewsAnalysisResult, dict]:
    """Runs the combined summary+risks+opportunities+sentiment call for one company.
    Returns (parsed_result, usage_dict) where usage_dict has input/output token counts."""
    settings = load_llm_settings()
    client = get_client()

    response = client.messages.parse(
        model=model or settings["model_batch"],
        max_tokens=settings["max_output_tokens"],
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[{"role": "user", "content": user_prompt}],
        output_format=NewsAnalysisResult,
    )

    usage = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "cache_read_input_tokens": getattr(response.usage, "cache_read_input_tokens", 0) or 0,
        "cache_creation_input_tokens": getattr(response.usage, "cache_creation_input_tokens", 0) or 0,
    }
    return response.parsed_output, usage


def chat(messages: list[dict], model: str | None = None, max_tokens: int = 1024) -> str:
    """Live, on-demand call for the AI Research Assistant dashboard page. Never cached."""
    settings = load_llm_settings()
    client = get_client()

    response = client.messages.create(
        model=model or settings["model_interactive"],
        max_tokens=max_tokens,
        messages=messages,
    )
    return "".join(block.text for block in response.content if block.type == "text")
