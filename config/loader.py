"""Shared YAML config loaders — used by ingestion, scoring, analysis, and the dashboard
so the watchlist/weights/LLM settings are each parsed in exactly one place."""

from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).resolve().parent


def _load_yaml(filename: str) -> dict:
    with open(CONFIG_DIR / filename, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_watchlist() -> list[dict]:
    return _load_yaml("watchlist.yaml")["companies"]


def load_scoring_weights() -> dict:
    return _load_yaml("scoring_weights.yaml")


def load_llm_settings() -> dict:
    return _load_yaml("llm_settings.yaml")
