"""Reproducible CSV preparation. Run: python -m hoopscout.data."""

import argparse
import json
from pathlib import Path
import re
from zipfile import ZipFile

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STATS_FILE = "nba_2022-23_all_stats_with_salary.csv"
SALARY_FILE = "nba_salaries.csv"
TEXT_COLUMNS = {"player_name", "player_id", "position", "team", "season"}
INTEGER_COLUMNS = {"salary", "age", "gp", "gs", "total_minutes"}


def column_name(name: str) -> str:
    """Keep familiar basketball abbreviations, with explicit pct/rate suffixes."""
    special = {"Player-additional": "player_id", "3PAr": "three_point_attempt_rate",
               "FTr": "free_throw_attempt_rate", "WS/48": "ws_per_48"}
    if name in special:
        return special[name]
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace("%", "_pct")).strip("_")


def read_source(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    # These are exported row indexes, not basketball features.
    df = df.loc[:, ~df.columns.str.startswith("Unnamed:")].copy()
    df.columns = [column_name(c) for c in df.columns]
    for col in df:
        if col in TEXT_COLUMNS:
            df[col] = df[col].astype("string").str.strip().replace("", pd.NA)
        else:
            df[col] = pd.to_numeric(df[col], errors="raise")
    return df


def profile(df: pd.DataFrame) -> dict:
    return {
        "rows": len(df), "columns": len(df.columns),
        "column_names": list(df.columns),
        "missing_values": {c: int(n) for c, n in df.isna().sum().items() if n},
        "exact_duplicate_rows": int(df.duplicated().sum()),
        "duplicate_player_names": int(df.player_name.duplicated().sum()),
    }


def validate(df: pd.DataFrame) -> None:
    required = TEXT_COLUMNS | INTEGER_COLUMNS | {"pts", "ast", "trb", "3p_pct", "per", "ts_pct"}
    if not required.issubset(df.columns):
        raise ValueError(f"Missing required columns: {sorted(required - set(df.columns))}")
    if df.empty or df[list(TEXT_COLUMNS | INTEGER_COLUMNS)].isna().any().any():
        raise ValueError("Dataset is empty or required identity/filter values are missing")
    if df.player_id.duplicated().any() or df.player_name.duplicated().any():
        raise ValueError("Expected one record per player for this season")
    if (df[list(INTEGER_COLUMNS)] < 0).any().any() or (df.age < 18).any():
        raise ValueError("Invalid age or negative counts/salary")
    if (df.gs > df.gp).any():
        raise ValueError("Games started exceeds games played")
    # TS% can legitimately exceed 1; advanced percentage scales differ.
    for col in ["fg_pct", "3p_pct", "2p_pct", "ft_pct"]:
        if not df[col].dropna().between(0, 1).all():
            raise ValueError(f"Invalid shooting fraction: {col}")


def load_players(path: Path | str = ROOT / "data/processed/players.csv") -> pd.DataFrame:
    """Load prepared data with explicit types and validate the player table."""
    dtypes = {c: "string" for c in TEXT_COLUMNS}
    dtypes.update({c: "Int64" for c in INTEGER_COLUMNS})
    df = pd.read_csv(path, dtype=dtypes)
    for col in df.columns.difference(list(TEXT_COLUMNS | INTEGER_COLUMNS)):
        df[col] = pd.to_numeric(df[col], errors="raise").astype("Float64")
    validate(df)
    return df


def prepare(root: Path = ROOT) -> dict:
    root = Path(root)
    raw = root / "data/raw"
    processed = root / "data/processed"
    reports = root / "reports"
    for directory in (raw, processed, reports):
        directory.mkdir(parents=True, exist_ok=True)
    # Extract only the two expected members; never overwrite existing raw data.
    missing = [name for name in (STATS_FILE, SALARY_FILE) if not (raw / name).exists()]
    if missing:
        with ZipFile(root / "archive.zip") as archive:
            for name in missing:
                (raw / name).write_bytes(archive.read(name))
    stats, salaries = read_source(raw / STATS_FILE), read_source(raw / SALARY_FILE)
    report = {"sources": {STATS_FILE: profile(stats), SALARY_FILE: profile(salaries)}}
    stats, salaries = stats.drop_duplicates(), salaries.drop_duplicates()
    if stats.player_name.isna().any() or salaries.player_name.isna().any():
        raise ValueError("Missing player name prevents reliable source matching")
    if stats.player_name.duplicated().any() or salaries.player_name.duplicated().any():
        raise ValueError("Ambiguous player names; cannot safely join sources")
    if set(stats.player_name) != set(salaries.player_name):
        raise ValueError("Source player sets do not match")
    common = sorted(set(stats.columns) & set(salaries.columns) - {"player_name"})
    left = stats.set_index("player_name").sort_index()[common]
    right = salaries.set_index("player_name").sort_index()[common]
    mismatches = ~((left == right) | (left.isna() & right.isna()))
    if mismatches.any().any():
        raise ValueError("Shared source columns disagree; investigate before merging")
    players = stats.merge(salaries[["player_name", "player_id"]],
                          on="player_name", validate="one_to_one")
    players.insert(0, "season", "2022-23")
    validate(players)
    output = processed / "players.csv"
    players.to_csv(output, index=False)
    loaded = load_players(output)
    report.update({"shared_column_conflicts": 0, "processed": profile(loaded),
                   "season": "2022-23", "salary_range": [int(loaded.salary.min()), int(loaded.salary.max())],
                   "age_range": [int(loaded.age.min()), int(loaded.age.max())],
                   "multi_team_players": int(loaded.team.str.contains("/", regex=False).sum()),
                   "players_under_10_games": int((loaded.gp < 10).sum()),
                   "column_mapping": {c: column_name(c) for c in pd.read_csv(raw / STATS_FILE, nrows=0).columns if not c.startswith("Unnamed:")},
                   "policy": "Retain missing ratios, small samples, multi-team records and source values; no imputation or style labels."})
    (reports / "data_quality.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    report = prepare(args.root)
    print(json.dumps(report["processed"], indent=2))


if __name__ == "__main__":
    main()
