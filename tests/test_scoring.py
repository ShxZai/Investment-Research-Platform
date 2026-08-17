"""Fixed-input unit tests for the scoring formulas — no DB connection needed."""

import pytest

from scoring.score_engine import (
    compute_final_score,
    compute_quant_subscore,
    compute_risk_penalty,
    compute_sentiment_subscore,
)

WEIGHTS = {
    "quant_weights": {
        "valuation": 0.25,
        "growth": 0.25,
        "profitability": 0.30,
        "leverage": 0.20,
    },
    "blend": {"quant_weight": 0.65, "sentiment_weight": 0.35},
    "risk_penalty": {"high": 8, "medium": 4, "low": 1, "max_penalty": 25},
    "metric_bands": {
        "pe_ratio": {"excellent": 15, "good": 25, "poor": 40},
        "pb_ratio": {"excellent": 2, "good": 4, "poor": 8},
        "ev_ebitda": {"excellent": 10, "good": 18, "poor": 30},
        "revenue_growth_yoy": {"excellent": 0.20, "good": 0.08, "poor": 0.0},
        "eps_growth_yoy": {"excellent": 0.15, "good": 0.05, "poor": -0.05},
        "gross_margin": {"excellent": 0.50, "good": 0.30, "poor": 0.10},
        "operating_margin": {"excellent": 0.25, "good": 0.12, "poor": 0.02},
        "net_margin": {"excellent": 0.20, "good": 0.10, "poor": 0.02},
        "roe": {"excellent": 0.20, "good": 0.10, "poor": 0.02},
        "roa": {"excellent": 0.10, "good": 0.05, "poor": 0.01},
        "free_cash_flow_margin": {"excellent": 0.20, "good": 0.10, "poor": 0.0},
        "debt_to_equity": {"excellent": 0.3, "good": 1.0, "poor": 2.5},
        "cash_to_debt": {"excellent": 1.0, "good": 0.4, "poor": 0.1},
    },
}

ALL_EXCELLENT_METRICS = {
    "pe_ratio": 10, "pb_ratio": 1, "ev_ebitda": 8,
    "revenue_growth_yoy": 0.30, "eps_growth_yoy": 0.25,
    "gross_margin": 0.60, "operating_margin": 0.30, "net_margin": 0.25,
    "roe": 0.25, "roa": 0.15, "free_cash_flow_margin": 0.25,
    "debt_to_equity": 0.1, "cash_to_debt": 2.0,
}

ALL_POOR_METRICS = {
    "pe_ratio": 60, "pb_ratio": 12, "ev_ebitda": 45,
    "revenue_growth_yoy": -0.10, "eps_growth_yoy": -0.20,
    "gross_margin": 0.05, "operating_margin": -0.05, "net_margin": -0.05,
    "roe": -0.05, "roa": -0.02, "free_cash_flow_margin": -0.10,
    "debt_to_equity": 5.0, "cash_to_debt": 0.01,
}


def test_all_excellent_metrics_score_near_100():
    score, breakdown = compute_quant_subscore(ALL_EXCELLENT_METRICS, WEIGHTS)
    assert score == pytest.approx(100.0, abs=0.01)
    assert "missing_categories" not in breakdown


def test_all_poor_metrics_score_near_0():
    score, _ = compute_quant_subscore(ALL_POOR_METRICS, WEIGHTS)
    assert score == pytest.approx(0.0, abs=0.01)


def test_missing_metrics_renormalize_without_crashing():
    partial = {"pe_ratio": 10, "pb_ratio": None, "ev_ebitda": None}
    score, breakdown = compute_quant_subscore(partial, WEIGHTS)
    assert score == pytest.approx(100.0, abs=0.01)  # only valuation category present, and it's excellent
    assert set(breakdown["missing_categories"]) == {"growth", "profitability", "leverage"}


def test_no_metrics_at_all_defaults_to_neutral():
    score, breakdown = compute_quant_subscore({}, WEIGHTS)
    assert score == 50.0
    assert "note" in breakdown


def test_sentiment_subscore_maps_range_and_blends_toward_neutral():
    assert compute_sentiment_subscore(1.0, 1.0) == pytest.approx(100.0)
    assert compute_sentiment_subscore(-1.0, 1.0) == pytest.approx(0.0)
    assert compute_sentiment_subscore(0.0, 1.0) == pytest.approx(50.0)
    # low confidence pulls a bullish reading back toward neutral
    assert compute_sentiment_subscore(1.0, 0.0) == pytest.approx(50.0)
    assert compute_sentiment_subscore(None, 0.8) is None


def test_risk_penalty_sums_by_severity_and_caps():
    risks = [{"severity": "high"}, {"severity": "high"}, {"severity": "medium"}]
    penalty, count = compute_risk_penalty(risks, WEIGHTS)
    assert penalty == pytest.approx(20.0)  # 8+8+4
    assert count == 3

    many_high_risks = [{"severity": "high"}] * 10
    penalty, _ = compute_risk_penalty(many_high_risks, WEIGHTS)
    assert penalty == 25  # capped at max_penalty


def test_final_score_blends_and_clips():
    final = compute_final_score(quant_score=100.0, sentiment_score=100.0, risk_penalty=0.0, weights_config=WEIGHTS)
    assert final == pytest.approx(100.0)

    final = compute_final_score(quant_score=100.0, sentiment_score=100.0, risk_penalty=150.0, weights_config=WEIGHTS)
    assert final == 0.0  # clipped, not negative

    final_no_sentiment = compute_final_score(quant_score=80.0, sentiment_score=None, risk_penalty=10.0, weights_config=WEIGHTS)
    assert final_no_sentiment == pytest.approx(70.0)
