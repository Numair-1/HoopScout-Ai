# Phase 1 findings

## Inputs and output

The supplied archive contains two CSVs and no source documentation or license:

| File | Rows | Original columns | Exact duplicates | Duplicate names |
| --- | ---: | ---: | ---: | ---: |
| nba_2022-23_all_stats_with_salary.csv | 467 | 52 | 0 | 0 |
| nba_salaries.csv | 467 | 32 | 0 | 0 |

Each CSV includes one redundant unnamed row-index column, removed during preparation. Duplicate checks also exclude this index. Both files contain exactly the same player names and values in shared columns; they should not be concatenated. The advanced-statistics file is the main table. The salary file supplies 467 complete, unique player IDs through `Player-additional`. The output includes those IDs and `season = 2022-23`, giving **467 rows and 53 columns**. All original feature values are preserved.

## Missing values

| Source column | Advanced-statistics CSV | Salary CSV |
| --- | ---: | ---: |
| FG% | 1 | 1 |
| 3P% | 13 | 13 |
| 2P% | 4 | 4 |
| eFG% | 1 | 1 |
| FT% | 23 | 23 |
| TS% | 1 | Not present |
| 3PAr | 1 | Not present |
| FTr | 1 | Not present |

The output retains 45 missing cells across eight columns. No names, player IDs, salaries, ages, positions or teams are missing. Missing shooting fractions coincide with zero recorded attempts, consistent with undefined percentages. Missing TS%, 3PAr and FTr occur for Alondes Williams, who has zero recorded field-goal and free-throw attempts. Missing values remain nullable numeric values, not zero or an invented average. Future scoring must explicitly handle unavailable features.

## Relevant columns and units

Names use lowercase with underscores, `%` becomes `_pct`, and all mappings are recorded in `data_quality.json`. Columns starting with digits, such as `3p_pct`, are accessed with bracket notation.

| Purpose | Prepared columns | Interpretation |
| --- | --- | --- |
| Identity/context | player_id, player_name, season, team | Historical player-season records; slash-separated teams preserved |
| Recruitment filters | salary, age, position | Salary appears to be annual USD; age is historical, not current; compound positions preserved |
| Sample size | gp, gs, mp, total_minutes | Games played/started, minutes per game, season minutes |
| Scoring/shooting | pts, fg, fga, 3p, 3pa, 2p, 2pa, ft, fta | Per-game values as supplied |
| Shooting efficiency | fg_pct, 3p_pct, 2p_pct, ft_pct, efg_pct, ts_pct | Fractions, e.g. 0.427 means 42.7%; TS%/eFG% can exceed 1 |
| Rebounding/playmaking | orb, drb, trb, ast, tov | Per-game rebounds, assists, turnovers |
| Defense/discipline | stl, blk, pf | Per-game steals, blocks, fouls; partial defensive indicators |
| Shot mix | three_point_attempt_rate, free_throw_attempt_rate | 3PA/FGA and FTA/FGA ratios |
| Advanced percentages | orb_pct, drb_pct, trb_pct, ast_pct, stl_pct, blk_pct, tov_pct, usg_pct | Percentage points as supplied; 30.0 means 30%, unlike shooting fractions |
| Overall contribution | per, ows, dws, ws, ws_per_48, obpm, dbpm, bpm, vorp | Efficiency, win shares, box plus/minus and value over replacement |

These conventional basketball column interpretations are inferred from headers and values; the archive provides no authoritative data dictionary. Negative advanced impact metrics can be valid and are retained. No normalization, ranking, imputation or inferred style labels are applied in Phase 1.

## Limitations before later phases

- The dataset represents 2022–23, not current recruitment availability, salary, age or team membership. Salary contract scope/currency and dataset provenance/license need confirmation from the dataset provider.
- No explicit playing-style labels, contract expiry, injury history or free-agent status are supplied. Playing-style inference belongs to a later phase.
- Multi-team records describe a season across teams; they are not evidence of a current team. Compound positions remain intact for later multi-position filtering.
- Low-minute and low-game players remain in the dataset. Future rankings should account for sample size. Very high percentages for tiny samples are not automatically errors.
- Only the supplied 467 players are covered; league-wide completeness is not established.

## Validation

The offline tests prepare from the original archive in a temporary directory, load with explicit numeric/string types, verify row and unique-ID counts, compare every source feature to the prepared output, confirm missing values and multi-team strings are preserved, check byte-for-byte repeatability, and confirm conflicting salaries across sources are rejected. No agents or frontend are built.
