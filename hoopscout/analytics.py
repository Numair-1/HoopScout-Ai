"""Offline, explainable rankings using the cleaned player-season table."""

from dataclasses import dataclass
import math
from numbers import Integral, Real

import pandas as pd

# metric: (weight, higher_is_better). Weights sum to one per style.
STYLES = {
    "scoring": {"pts": (0.65, True), "ts_pct": (0.25, True), "ft": (0.10, True)},
    "three-point shooting": {"3p": (0.45, True), "3p_pct": (0.35, True), "3pa": (0.20, True)},
    "playmaking": {"ast": (0.60, True), "ast_pct": (0.25, True), "tov": (0.15, False)},
    "defense": {"stl": (0.30, True), "blk": (0.30, True), "dbpm": (0.25, True), "dws": (0.15, True)},
    "rebounding": {"trb": (0.50, True), "orb": (0.25, True), "trb_pct": (0.25, True)},
    "balanced performance": {"pts": (0.20, True), "ts_pct": (0.15, True), "ast": (0.20, True),
                             "trb": (0.20, True), "stl": (0.10, True), "blk": (0.10, True),
                             "tov": (0.05, False)},
}
POSITIONS = {"PG", "SG", "SF", "PF", "C"}
BREAKDOWN_COLUMNS = ["player_id", "player_name", "metric", "value", "weight",
                     "higher_is_better", "reference_min", "reference_max",
                     "normalized_score", "contribution"]


@dataclass
class RankingResult:
    players: pd.DataFrame
    breakdown: pd.DataFrame
    unscored: pd.DataFrame
    message: str
    reference_count: int


def _number(value, name, *, integer=False, optional=False):
    if value is None and optional:
        return
    if (isinstance(value, bool) or not isinstance(value, Real)
            or not math.isfinite(value) or value < 0
            or (integer and not isinstance(value, Integral))):
        kind = "non-negative integer" if integer else "finite non-negative number"
        raise ValueError(f"{name} must be a {kind}")


def _positions(position):
    if position is None:
        return None
    if isinstance(position, str):
        position = position.split("-")
    if not isinstance(position, (list, tuple, set)) or not position:
        raise ValueError("position must be PG, SG, SF, PF, C, or a nonempty list of these")
    if any(not isinstance(p, str) for p in position):
        raise ValueError("Positions must be strings")
    selected = {p.strip().upper() for p in position}
    if not selected <= POSITIONS:
        raise ValueError("Unknown position; use PG, SG, SF, PF or C")
    return selected


def _check_frame(players, metrics=()):
    if not isinstance(players, pd.DataFrame):
        raise ValueError("players must be a Pandas DataFrame")
    required = {"player_id", "player_name", "position", "salary", "age", "gp"} | set(metrics)
    missing = required - set(players.columns)
    if missing:
        raise ValueError(f"Missing columns: {', '.join(sorted(missing))}")
    if players.player_id.isna().any() or players.player_id.duplicated().any():
        raise ValueError("player_id must be present and unique")
    for col in {"salary", "age", "gp"} | set(metrics):
        if not pd.api.types.is_numeric_dtype(players[col]):
            raise ValueError(f"{col} must be numeric")
        if players[col].dropna().isin([float("inf"), float("-inf")]).any():
            raise ValueError(f"{col} contains non-finite values")
    if (players[["salary", "age", "gp"]] < 0).any().any():
        raise ValueError("salary, age and gp cannot be negative")


def filter_players(players, *, position=None, max_salary=None, max_age=None, min_games=20):
    """Inclusive filters. Multiple requested positions match ANY listed position."""
    _number(max_salary, "max_salary", optional=True)
    _number(max_age, "max_age", optional=True)
    _number(min_games, "min_games", integer=True)
    selected = _positions(position)
    _check_frame(players)
    # Unknown eligibility values never silently qualify, even without a cap.
    mask = players[["salary", "age", "gp", "position"]].notna().all(axis=1) & players.gp.ge(min_games)
    if max_salary is not None:
        mask &= players.salary.le(max_salary)
    if max_age is not None:
        mask &= players.age.le(max_age)
    if selected is not None:
        mask &= players.position.map(
            lambda p: isinstance(p, str) and bool(selected & set(p.upper().split("-"))))
    return players.loc[mask.fillna(False)].copy().reset_index(drop=True)


def rank_players(players, style="balanced performance", *, position=None,
                 max_salary=None, max_age=None, min_games=20, top_n=5):
    """Return ranked original statistics, long-form explanations and unscored rows.

    Normalize against all eligible-by-games records BEFORE salary/age/position
    filters. Missing style metrics exclude a player from scoring (no imputation).
    """
    if not isinstance(style, str) or style.strip().lower() not in STYLES:
        raise ValueError(f"Unknown style; choose from: {', '.join(STYLES)}")
    style = style.strip().lower()
    _number(top_n, "top_n", integer=True)
    if top_n == 0:
        raise ValueError("top_n must be at least 1")
    weights = STYLES[style]
    _check_frame(players, weights)
    reference = filter_players(players, min_games=min_games)
    eligible = filter_players(reference, position=position, max_salary=max_salary,
                              max_age=max_age, min_games=min_games)
    missing = eligible[list(weights)].isna()
    unscored = eligible.loc[missing.any(axis=1)].copy()
    unscored["missing_metrics"] = missing.loc[missing.any(axis=1)].apply(
        lambda row: [col for col in weights if row[col]], axis=1).astype(object)
    scored = eligible.loc[~missing.any(axis=1)].copy()
    scored["ranking_score"] = 0.0
    parts = []
    for metric, (weight, higher) in weights.items():
        low, high = reference[metric].min(), reference[metric].max()
        if scored.empty:
            continue
        # A constant/singleton reference gives neutral, non-discriminating credit.
        normalized = (scored[metric] - low) / (high - low) if high != low else pd.Series(0.5, index=scored.index)
        if not higher:
            normalized = 1 - normalized
        contribution = normalized * weight * 100
        scored["ranking_score"] += contribution
        part = scored[["player_id", "player_name"]].copy()
        for key, value in {"metric": metric, "value": scored[metric], "weight": weight,
                           "higher_is_better": higher, "reference_min": low, "reference_max": high,
                           "normalized_score": normalized, "contribution": contribution}.items():
            part[key] = value
        parts.append(part)
    scored = scored.sort_values(["ranking_score", "salary", "player_id"],
                                ascending=[False, True, True]).head(top_n).reset_index(drop=True)
    scored.insert(0, "rank", range(1, len(scored) + 1))
    breakdown = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=BREAKDOWN_COLUMNS)
    breakdown = breakdown.loc[breakdown.player_id.isin(scored.player_id)].reset_index(drop=True)
    message = f"Returned {len(scored)} players; {len(unscored)} eligible players lack required style metrics."
    if eligible.empty:
        message = "No players match the filters."
    elif scored.empty:
        message = "No eligible players have all required style metrics."
    return RankingResult(scored, breakdown, unscored, message, len(reference))


def compare_players(players, player_ids, style="balanced performance", *, min_games=20):
    """Compare two or more unique IDs against the same full reference population.

    Returns the same result shape as ranking. Insufficient-game selections raise
    ValueError; selections lacking style metrics appear in result.unscored.
    """
    _check_frame(players)
    if (not isinstance(player_ids, (list, tuple)) or len(player_ids) < 2
            or any(not isinstance(p, str) for p in player_ids)
            or len(set(player_ids)) != len(player_ids)):
        raise ValueError("Provide at least two distinct player IDs as a list")
    unknown = set(player_ids) - set(players.player_id)
    if unknown:
        raise ValueError(f"Unknown player IDs: {', '.join(sorted(unknown))}")
    eligible = filter_players(players, min_games=min_games)
    excluded = set(player_ids) - set(eligible.player_id)
    if excluded:
        raise ValueError(f"Selected players fail eligibility/min_games: {', '.join(sorted(excluded))}")
    result = rank_players(players, style, min_games=min_games, top_n=max(1, len(players)))
    result.players = result.players.loc[result.players.player_id.isin(player_ids)].reset_index(drop=True)
    result.players = result.players.rename(columns={"rank": "population_rank"})
    result.breakdown = result.breakdown.loc[result.breakdown.player_id.isin(player_ids)].reset_index(drop=True)
    result.unscored = result.unscored.loc[result.unscored.player_id.isin(player_ids)].reset_index(drop=True)
    result.message = f"Compared {len(result.players)} scored players; {len(result.unscored)} lack required style metrics."
    return result
