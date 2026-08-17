"""Pure, DB-agnostic blended scoring formula. All weights and metric-band
thresholds come from config/scoring_weights.yaml — this module implements only
the *shape* of the formula (band -> category weight -> blend -> risk penalty).

score_company() is the only function that touches the DB; everything else is a
plain function of dicts, independently testable with no DB connection needed.
"""

import hashlib
import json

from scoring.metrics import compute_all_metrics

METRIC_CATEGORIES = {
    "valuation": ["pe_ratio", "pb_ratio", "ev_ebitda"],
    "growth": ["revenue_growth_yoy", "eps_growth_yoy"],
    "profitability": ["gross_margin", "operating_margin", "net_margin", "roe", "roa", "free_cash_flow_margin"],
    "leverage": ["debt_to_equity", "cash_to_debt"],
}

LOWER_IS_BETTER = {"pe_ratio", "pb_ratio", "ev_ebitda", "debt_to_equity"}


def _band_score(value: float, excellent: float, good: float, poor: float, higher_is_better: bool) -> float:
    """Piecewise-linear 0-100 score: poor->0, good->50, excellent->100 (or the
    mirror image for lower-is-better metrics)."""
    if not higher_is_better:
        value, excellent, good, poor = -value, -excellent, -good, -poor

    if value >= excellent:
        score = 100.0
    elif value <= poor:
        score = 0.0
    elif value >= good:
        frac = (value - good) / (excellent - good) if excellent != good else 1.0
        score = 50 + frac * 50
    else:
        frac = (value - poor) / (good - poor) if good != poor else 1.0
        score = frac * 50

    return max(0.0, min(100.0, score))


def compute_quant_subscore(metrics: dict, weights_config: dict) -> tuple[float, dict]:
    """Missing metrics are excluded and remaining category weights renormalized —
    an incomplete filing isn't unfairly punished. Returns (score, breakdown)."""
    bands = weights_config["metric_bands"]
    quant_weights = weights_config["quant_weights"]

    category_scores: dict[str, float] = {}
    for category, metric_names in METRIC_CATEGORIES.items():
        scored = []
        for name in metric_names:
            value, band = metrics.get(name), bands.get(name)
            if value is None or band is None:
                continue
            higher_is_better = name not in LOWER_IS_BETTER
            scored.append(_band_score(value, band["excellent"], band["good"], band["poor"], higher_is_better))
        if scored:
            category_scores[category] = sum(scored) / len(scored)

    available_weights = {c: w for c, w in quant_weights.items() if c in category_scores}
    total_weight = sum(available_weights.values())

    breakdown = {c: round(s, 1) for c, s in category_scores.items()}
    missing = [c for c in quant_weights if c not in category_scores]
    if missing:
        breakdown["missing_categories"] = missing

    if total_weight == 0:
        return 50.0, {**breakdown, "note": "no quant metrics available, defaulted to neutral"}

    quant_score = sum(category_scores[c] * (w / total_weight) for c, w in available_weights.items())
    return quant_score, breakdown


def compute_sentiment_subscore(sentiment_score: float | None, confidence: float | None) -> float | None:
    """Maps -1..1 to 0-100, then blends toward neutral (50) proportional to
    1 - confidence so low-confidence LLM analyses don't swing the score hard."""
    if sentiment_score is None:
        return None
    base = (sentiment_score + 1) * 50
    conf = 0.5 if confidence is None else confidence
    return base * conf + 50 * (1 - conf)


def compute_risk_penalty(risks: list[dict], weights_config: dict) -> tuple[float, int]:
    penalty_cfg = weights_config["risk_penalty"]
    total = sum(penalty_cfg.get(r.get("severity", "low"), 0) for r in risks)
    return min(total, penalty_cfg.get("max_penalty", total)), len(risks)


def compute_final_score(
    quant_score: float, sentiment_score: float | None, risk_penalty: float, weights_config: dict
) -> float:
    blend = weights_config["blend"]
    if sentiment_score is None:
        final = quant_score - risk_penalty
    else:
        final = (
            blend["quant_weight"] * quant_score
            + blend["sentiment_weight"] * sentiment_score
            - risk_penalty
        )
    return max(0.0, min(100.0, final))


def weights_config_hash(weights_config: dict) -> str:
    return hashlib.sha256(json.dumps(weights_config, sort_keys=True).encode("utf-8")).hexdigest()


def score_company(conn, company_id: int, weights_config: dict) -> dict | None:
    """Pulls latest inputs from the DB, computes the blended score, and inserts
    a new company_scores row (never updates — this is what makes scores
    versioned so history is never lost). Returns the row dict, or None if there
    isn't even a most-recent fundamentals row to score from."""
    fundamentals_rows = conn.execute(
        """SELECT * FROM fundamentals WHERE company_id = ? AND period_type = 'FY'
           ORDER BY period_end_date DESC LIMIT 2""",
        (company_id,),
    ).fetchall()
    if not fundamentals_rows:
        return None
    current = dict(fundamentals_rows[0])
    prior = dict(fundamentals_rows[1]) if len(fundamentals_rows) > 1 else None

    key_stats_row = conn.execute(
        """SELECT * FROM key_stats_snapshots WHERE company_id = ?
           ORDER BY snapshot_date DESC LIMIT 1""",
        (company_id,),
    ).fetchone()
    key_stats = dict(key_stats_row) if key_stats_row else {}

    llm_row = conn.execute(
        """SELECT * FROM llm_news_analysis WHERE company_id = ?
           ORDER BY created_at DESC LIMIT 1""",
        (company_id,),
    ).fetchone()

    metrics = compute_all_metrics(current, prior, key_stats)
    quant_score, quant_breakdown = compute_quant_subscore(metrics, weights_config)

    sentiment_score, risks, risk_penalty, risk_count, llm_analysis_id = None, [], 0.0, 0, None
    if llm_row:
        llm_analysis_id = llm_row["id"]
        sentiment_score = compute_sentiment_subscore(llm_row["sentiment_score"], llm_row["confidence"])
        risks = json.loads(llm_row["risks"] or "[]")
        risk_penalty, risk_count = compute_risk_penalty(risks, weights_config)

    final_score = compute_final_score(quant_score, sentiment_score, risk_penalty, weights_config)

    breakdown = {
        "metrics": {k: (round(v, 4) if v is not None else None) for k, v in metrics.items()},
        "quant_categories": quant_breakdown,
    }

    row = {
        "company_id": company_id,
        "weights_config_hash": weights_config_hash(weights_config),
        "quant_score": quant_score,
        "sentiment_score": sentiment_score,
        "risk_flag_count": risk_count,
        "risk_penalty": risk_penalty,
        "final_score": final_score,
        "component_breakdown": json.dumps(breakdown),
        "fundamentals_id": current["id"],
        "llm_analysis_id": llm_analysis_id,
    }
    columns = ", ".join(row.keys())
    placeholders = ", ".join(f":{k}" for k in row)
    conn.execute(f"INSERT INTO company_scores ({columns}) VALUES ({placeholders})", row)
    return row
