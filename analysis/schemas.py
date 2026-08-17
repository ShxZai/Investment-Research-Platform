"""Structured-output schema for the combined news analysis call. One call per
company produces all of: summary, risks, opportunities, and sentiment — see
PLAN.md's "LLM Analysis Layer" section for why this is a single call, not three."""

from typing import Literal

from pydantic import BaseModel, Field


class RiskItem(BaseModel):
    description: str
    category: Literal[
        "regulatory", "competitive", "operational", "financial", "macro", "legal", "other"
    ]
    severity: Literal["low", "medium", "high"]


class OpportunityItem(BaseModel):
    description: str
    category: Literal[
        "growth", "product", "market_expansion", "cost", "partnership", "other"
    ]
    potential_impact: Literal["low", "medium", "high"]


class NewsAnalysisResult(BaseModel):
    summary: str = Field(description="2-4 sentence synthesis across all input articles")
    risks: list[RiskItem]
    opportunities: list[OpportunityItem]
    sentiment_score: float = Field(ge=-1.0, le=1.0, description="-1.0 very bearish to 1.0 very bullish")
    sentiment_label: Literal["bearish", "neutral", "bullish"]
    confidence: float = Field(ge=0.0, le=1.0, description="model's self-assessed confidence given article volume/recency")
    key_themes: list[str]
