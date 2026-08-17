"""Pure ratio functions. Each takes plain dicts (a fundamentals row, a prior-period
fundamentals row, and/or a key_stats_snapshots row) and returns a float or None if
an input is missing — never raises, so one missing line item never blocks the rest
of a company's scoring."""


def _safe_div(numerator, denominator):
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


# --- valuation (from key_stats_snapshots) ---

def pe_ratio(key_stats: dict) -> float | None:
    return key_stats.get("pe_ratio")


def pb_ratio(key_stats: dict) -> float | None:
    return key_stats.get("pb_ratio")


def ev_ebitda(key_stats: dict) -> float | None:
    return key_stats.get("ev_ebitda")


# --- growth (current vs. prior-period fundamentals) ---

def revenue_growth_yoy(current: dict, prior: dict | None) -> float | None:
    if not prior:
        return None
    rev_c, rev_p = current.get("revenue"), prior.get("revenue")
    if rev_c is None or rev_p is None or rev_p == 0:
        return None
    return (rev_c - rev_p) / abs(rev_p)


def eps_growth_yoy(current: dict, prior: dict | None) -> float | None:
    if not prior:
        return None
    eps_c, eps_p = current.get("eps_diluted"), prior.get("eps_diluted")
    if eps_c is None or eps_p is None or eps_p == 0:
        return None
    return (eps_c - eps_p) / abs(eps_p)


# --- profitability (from fundamentals) ---

def gross_margin(fundamentals: dict) -> float | None:
    return _safe_div(fundamentals.get("gross_profit"), fundamentals.get("revenue"))


def operating_margin(fundamentals: dict) -> float | None:
    return _safe_div(fundamentals.get("operating_income"), fundamentals.get("revenue"))


def net_margin(fundamentals: dict) -> float | None:
    return _safe_div(fundamentals.get("net_income"), fundamentals.get("revenue"))


def roe(fundamentals: dict) -> float | None:
    return _safe_div(fundamentals.get("net_income"), fundamentals.get("total_equity"))


def roa(fundamentals: dict) -> float | None:
    return _safe_div(fundamentals.get("net_income"), fundamentals.get("total_assets"))


def free_cash_flow_margin(fundamentals: dict) -> float | None:
    return _safe_div(fundamentals.get("free_cash_flow"), fundamentals.get("revenue"))


# --- leverage (from fundamentals) ---

def debt_to_equity(fundamentals: dict) -> float | None:
    return _safe_div(fundamentals.get("total_debt"), fundamentals.get("total_equity"))


def cash_to_debt(fundamentals: dict) -> float | None:
    return _safe_div(fundamentals.get("cash_and_equivalents"), fundamentals.get("total_debt"))


def compute_all_metrics(fundamentals: dict, prior_fundamentals: dict | None, key_stats: dict) -> dict:
    """Returns the flat {metric_name: value|None} dict that score_engine.py consumes."""
    return {
        "pe_ratio": pe_ratio(key_stats),
        "pb_ratio": pb_ratio(key_stats),
        "ev_ebitda": ev_ebitda(key_stats),
        "revenue_growth_yoy": revenue_growth_yoy(fundamentals, prior_fundamentals),
        "eps_growth_yoy": eps_growth_yoy(fundamentals, prior_fundamentals),
        "gross_margin": gross_margin(fundamentals),
        "operating_margin": operating_margin(fundamentals),
        "net_margin": net_margin(fundamentals),
        "roe": roe(fundamentals),
        "roa": roa(fundamentals),
        "free_cash_flow_margin": free_cash_flow_margin(fundamentals),
        "debt_to_equity": debt_to_equity(fundamentals),
        "cash_to_debt": cash_to_debt(fundamentals),
    }
