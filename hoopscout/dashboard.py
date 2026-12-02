"""Local dashboard analytics and lightweight API-run protection."""
import hashlib
import json
import math
import os
import threading
import time

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .agents import NOTICE, RecruitmentSystem, records
from .analytics import rank_players

COLORS = ["#51DFC5", "#FF9855", "#88A7FF", "#ECA9E8", "#F4D475"]


class ApiGate:
    def __init__(self):
        self.lock = threading.Lock()
        self.until = 0.0

    @property
    def remaining(self):
        return max(0, math.ceil(self.until - time.time()))


def local_result(players, filters):
    ranking = rank_players(players, **filters)
    return {"status": "completed" if len(ranking.players) else "empty", "mode": "local",
            "notice": NOTICE, "filters": filters, "shortlist": records(ranking.players),
            "breakdown": records(ranking.breakdown), "unscored": records(ranking.unscored),
            "message": ranking.message, "agent_outputs": {}, "flags": [],
            "trace": [{"step": 1, "agent": "local_analytics", "action": "rank_players",
                       "status": "completed", "decision": "User-approved manual filters; no API calls or AI agent findings.",
                       "arguments": filters}]}


def execute_ai(request, players, gate, cache):
    fingerprint = hashlib.sha256(pd.util.hash_pandas_object(players, index=True).values.tobytes()).hexdigest()
    cache_key = hashlib.sha256(json.dumps([request, fingerprint, os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")]).encode()).hexdigest()
    if cache_key in cache:
        return {**cache[cache_key], "reused": True}
    if not gate.lock.acquire(blocking=False):
        return {"status": "error", "error": "busy", "trace": []}
    try:
        if gate.remaining:
            return {"status": "error", "error": "local_cooldown", "retry_after": gate.remaining, "trace": []}
        gate.until = time.time() + 60
        result = RecruitmentSystem().run(request, players)
        result["mode"] = "ai"
        # Shared per-process pacing; repeated approved results use the session cache.
        delay = 60.0
        if result.get("error") == "rate_limit":
            try:
                delay = max(delay, float(result.get("provider_error", {}).get("retry-after", 60)))
            except (TypeError, ValueError):
                pass
        gate.until = time.time() + delay
        if result.get("status") == "completed":
            if len(cache) >= 5:
                cache.pop(next(iter(cache)))
            cache[cache_key] = result
        return result
    finally:
        gate.lock.release()


def chart_style(fig, height=390):
    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#101D33",
                      font=dict(family="Arial", color="#D8E3F2", size=13), height=height,
                      margin=dict(l=15, r=15, t=30, b=15), legend_title_text="",
                      legend=dict(orientation="h", y=1.12, x=0))
    return fig


def salary_chart(frame):
    display = frame.copy()
    display["Salary ($M)"] = display.salary / 1_000_000
    figure = px.scatter(display, x="Salary ($M)", y="ranking_score", color="position",
                        size="gp", size_max=23, color_discrete_sequence=COLORS,
                        hover_name="player_name", hover_data={"age": True, "gp": True, "pts": ":.1f", "ranking_score": ":.2f"},
                        labels={"ranking_score": "Style score / 100", "position": "Position", "gp": "Games", "pts": "PPG"})
    figure.update_traces(marker=dict(line=dict(width=1, color="#D5E4F0"), opacity=0.85))
    figure.update_yaxes(range=[0, 105], gridcolor="#243149")
    figure.update_xaxes(tickprefix="$", ticksuffix="M", gridcolor="#243149")
    return chart_style(figure)


def radar_chart(players, selected_ids, min_games=20):
    """Observed-stat percentiles within the games-qualified cohort, never imputed."""
    metrics = {"pts": "Scoring · PPG", "trb": "Rebounds · RPG", "ast": "Assists · APG",
               "stl": "Steals", "blk": "Blocks", "3p_pct": "3P accuracy"}
    cohort = players.loc[players.gp >= min_games].set_index("player_id")
    percentiles = cohort[list(metrics)].rank(pct=True) * 100
    fig = go.Figure()
    for number, pid in enumerate(selected_ids[:4]):
        if pid not in cohort.index:
            continue
        values = [None if pd.isna(percentiles.loc[pid, m]) else float(percentiles.loc[pid, m]) for m in metrics]
        raw = [None if pd.isna(cohort.loc[pid, m]) else float(cohort.loc[pid, m]) for m in metrics]
        fig.add_trace(go.Scatterpolar(name=cohort.loc[pid, "player_name"],
            r=values + values[:1], theta=list(metrics.values()) + list(metrics.values())[:1],
            customdata=raw + raw[:1], mode="lines+markers", connectgaps=False,
            fill="toself" if None not in values else "none", line=dict(color=COLORS[number]),
            hovertemplate="%{theta}<br>Percentile: %{r:.1f}<br>Recorded value: %{customdata:.3g}<extra>%{fullData.name}</extra>"))
    fig.update_layout(polar=dict(bgcolor="#101D33", radialaxis=dict(range=[0, 100], gridcolor="#34415A", tickfont_size=10),
                                 angularaxis=dict(gridcolor="#34415A")))
    return chart_style(fig, 420)
