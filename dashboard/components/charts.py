"""Plotly chart builders. Categorical colors use the Okabe-Ito palette (fixed
order, colorblind-safe) so identity is never color-alone-ambiguous across the
up-to-5 companies on the comparison page. Every chart uses a single axis."""

import pandas as pd
import plotly.graph_objects as go

# Fixed-order, colorblind-safe categorical palette (Okabe & Ito, 2008).
CATEGORICAL_PALETTE = [
    "#0072B2", "#E69F00", "#009E73", "#CC79A7",
    "#56B4E9", "#D55E00", "#F0E442", "#999999",
]

SEQUENTIAL_HUE = "#0072B2"
STATUS_COLORS = {"good": "#2E7D32", "warning": "#ED6C02", "critical": "#C62828"}

_LAYOUT_DEFAULTS = dict(
    template="plotly_white",
    margin=dict(l=40, r=20, t=40, b=40),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    hovermode="x unified",
)


def price_history_chart(df: pd.DataFrame, ticker: str) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["date"], y=df["close"], mode="lines", name=ticker,
            line=dict(color=SEQUENTIAL_HUE, width=2),
        )
    )
    fig.update_layout(**_LAYOUT_DEFAULTS, title=f"{ticker} — Close Price", yaxis_title="Price ($)")
    fig.update_layout(showlegend=False)
    return fig


def comparison_price_chart(price_by_ticker: dict[str, pd.DataFrame]) -> go.Figure:
    """Normalized % change since the first common date, one line per ticker."""
    fig = go.Figure()
    for i, (ticker, df) in enumerate(price_by_ticker.items()):
        if df.empty:
            continue
        normalized = (df["close"] / df["close"].iloc[0] - 1.0) * 100
        color = CATEGORICAL_PALETTE[i % len(CATEGORICAL_PALETTE)]
        fig.add_trace(
            go.Scatter(
                x=df["date"], y=normalized, mode="lines", name=ticker,
                line=dict(color=color, width=2),
            )
        )
    fig.update_layout(**_LAYOUT_DEFAULTS, title="Price Performance (normalized)", yaxis_title="% change")
    return fig


def score_breakdown_chart(category_scores: dict[str, float]) -> go.Figure:
    """One consistent hue across category bars — this is a magnitude comparison
    across categories, not a multi-series identity chart, so no color-per-bar."""
    categories = list(category_scores.keys())
    values = list(category_scores.values())
    fig = go.Figure(
        go.Bar(
            x=values, y=categories, orientation="h",
            marker=dict(color=SEQUENTIAL_HUE),
            text=[f"{v:.0f}" for v in values],
            textposition="outside",
        )
    )
    fig.update_layout(
        **_LAYOUT_DEFAULTS, title="Score Breakdown", xaxis=dict(range=[0, 105], title="Score (0-100)"),
        showlegend=False,
    )
    return fig


def score_status_color(final_score: float) -> str:
    if final_score >= 65:
        return STATUS_COLORS["good"]
    if final_score >= 40:
        return STATUS_COLORS["warning"]
    return STATUS_COLORS["critical"]


def score_gauge(final_score: float) -> go.Figure:
    color = score_status_color(final_score)
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=final_score,
            gauge=dict(
                axis=dict(range=[0, 100]),
                bar=dict(color=color),
                steps=[
                    {"range": [0, 40], "color": "#f5f5f5"},
                    {"range": [40, 65], "color": "#eeeeee"},
                    {"range": [65, 100], "color": "#e8e8e8"},
                ],
            ),
        )
    )
    fig.update_layout(margin=dict(l=20, r=20, t=20, b=20), height=220)
    return fig
