# Phase 2: player analytics and rankings

Implemented in `hoopscout/analytics.py` using Pandas and the Python standard library only. No datasets, dependencies, APIs, agents or frontend were added. Input is the existing cleaned player table returned by `load_players()`.

## Filters

`filter_players(players, position=None, max_salary=None, max_age=None, min_games=20)` returns a copy. Boundaries are inclusive: salary <= cap, age <= cap, games >= threshold. `None` means no position/age/salary restriction. Minimum games is configurable as a non-negative integer, including zero. Salary and age caps must be finite non-negative numbers; booleans, numeric strings, NaN, infinity and negative limits raise clear `ValueError` messages.

Position codes are PG, SG, SF, PF and C, case-insensitive. A player tagged `PG-SG` matches either PG or SG. Lists such as `["PG", "SG"]` (or the string `PG-SG`) mean ANY requested position. Unknown positions and empty lists are rejected. Missing salary, age, games or position excludes a record because its eligibility cannot be established. No filtering mutates the source table.

## Scoring weights

Style names are case-insensitive. Weights sum to 1 and are centralized in `STYLES`. All metrics use actual cleaned column names. Higher is better except `tov`, where lower is better.

| Style | Metrics and weights | Rationale |
| --- | --- | --- |
| scoring | pts 65%, ts_pct 25%, ft 10% | Scoring production, efficiency, made free throws |
| three-point shooting | 3p 45%, 3p_pct 35%, 3pa 20% | Made threes, accuracy and attempt volume |
| playmaking | ast 60%, ast_pct 25%, tov 15% (lower) | Assist production and involvement, turnover penalty |
| defense | stl 30%, blk 30%, dbpm 25%, dws 15% | Box-score defensive activity and estimated contribution |
| rebounding | trb 50%, orb 25%, trb_pct 25% | Total and offensive rebounds, share of available rebounds |
| balanced performance | pts 20%, ts_pct 15%, ast 20%, trb 20%, stl 10%, blk 10%, tov 5% (lower) | Broad contributions across offense, rebounding and defensive activity |

These are explicit project heuristics, not learned or validated estimates of player value. Salary is an eligibility constraint, not part of the statistical score.

## Normalization and score formula

1. The reference population contains all input records with known eligibility fields and at least `min_games` games. Position, age and salary caps are applied AFTER establishing this population. Thus a tighter budget does not rescale a player's score. Changing the input dataset or games threshold can change scores.
2. For each metric, compute minimum and maximum over its observed reference values, ignoring missing values. Reference players may have another metric missing; each metric uses its own available observations.
3. For a higher-is-better metric, `normalized = (value - minimum) / (maximum - minimum)`. For turnovers, use `1 - normalized`. All normalized values are between 0 and 1. A constant metric or singleton reference receives 0.5 neutral credit, so it cannot distinguish players. An entirely missing metric prevents any player from being scored for that style.
4. Each metric contributes `100 * weight * normalized`. The player's `ranking_score` is the sum, on a 0–100 scale. This is relative suitability under these rules, not a success probability or a percentile. Raw values and scores are not rounded before ranking.
5. Sort by descending score, then ascending salary, then ascending player ID for deterministic ties. Return five players by default, or fewer if fewer can be scored. `top_n` can be set to a positive integer.

## Missing data and results

No statistics are imputed, changed to zero, or estimated. A player missing ANY required metric for the chosen style is not scored. The weights are not redistributed, avoiding comparisons based on different evidence. These players remain visible in `unscored`, including all their original statistics and a `missing_metrics` list. This conservative policy can omit otherwise suitable players; callers should show the exclusions, not silently discard them.

`rank_players(...)` returns a `RankingResult` containing:

- `players`: all original columns plus `rank` and `ranking_score` for the top recommendations.
- `breakdown`: one row per returned player/metric, with raw value, weight, direction, reference minimum/maximum, normalized score and contribution. Contributions sum to the ranking score.
- `unscored`: eligible players with incomplete style metrics.
- `message`: a concise outcome, including no matches or no scoreable players.
- `reference_count`: reference population size before recruitment filters.

An empty input with the expected schema or no matches returns empty result tables with stable columns and an explanatory message. Unknown styles, invalid filters, missing required columns, duplicate/missing player IDs, nonnumeric metrics and infinite metric values raise `ValueError`. Unexpected raw-data errors are not silently treated as no matches.

```python
from hoopscout.analytics import rank_players
from hoopscout.data import load_players

try:
    result = rank_players(load_players(), "scoring", max_salary=20_000_000,
                          max_age=30, min_games=20)
except ValueError as error:
    print(f"Invalid ranking request: {error}")
else:
    print(result.message)
    print(result.players[["player_name", "salary", "pts", "ranking_score"]])
    print(result.breakdown)
```

## Player comparison

`compare_players(players, player_ids, style="balanced performance", min_games=20)` takes two or more distinct player IDs, not names, and returns the same `RankingResult` structure. It uses the full reference population, not just the selected players, so scores are directly comparable with rankings for the same style and games threshold. `population_rank` records position in that full ranking; selected players are displayed in score order. Original statistics, salaries and score breakdowns are retained.

Unknown/duplicate IDs, fewer than two IDs, and selected players failing the games/eligibility threshold raise an explanatory `ValueError`. Selected players with missing style metrics appear in `unscored`; their original statistics can still be inspected there.

## Limitations

- These remain historical 2022–23 statistics, salaries, ages and team affiliations. Scores do not establish current availability or contract affordability.
- Defense is especially poorly captured by these proxies: steals/blocks may reward gambling, while DBPM and DWS are box-score estimates influenced by teammates, role, minutes and team performance. They do not measure matchup difficulty, positioning, switching, contests, communication or off-ball defense. This style is a statistical shortlist, not a definitive defensive assessment.
- Per-game production rewards playing time; DWS is cumulative. The 20-game default reduces very small samples but does not enforce a minutes or shot-attempt threshold. Three-point percentages can still be unstable at low volume.
- Min-max scaling is sensitive to outliers and population changes. Scores from different styles or games thresholds should not be treated as equivalent measurements.
- Metrics overlap (points/free throws, made threes/attempts, total/offensive rebounds), intentionally emphasizing parts of a style. The weights are subjective and may favor certain positions. Low turnovers can reward low offensive involvement.
- Styles are scoring preferences, not verified descriptions of a player's tactical role. No lineup compatibility, scouting film, injury information or external data is included.

## Tests

Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` from the project root. The suite includes 13 analytics tests and the two Phase 1 integration tests. It checks inclusive boundaries, compound positions, salary caps, default/configurable games thresholds, hand-calculated scores and breakdown sums, reverse-scored turnovers, constant metrics, singleton cohorts, deterministic ties, missing values, empty results, malformed requests/data, comparisons using the full population, source immutability and every style on the actual dataset.

## Verified example from the supplied dataset

Style: scoring. Salary cap: 20,000,000. Maximum age: 30. Minimum games: 20. All positions. Reference population: 376 players. Five recommendations returned; no eligible players lacked required scoring metrics. Values below are rounded only for display; salary currency is presumed USD as described in Phase 1.

| Rank | Player | Position | Salary | Age | GP | PTS | TS% (fraction) | FT | Score |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Zion Williamson | PF | 13,534,817 | 22 | 29 | 26.0 | 0.652 | 6.1 | 74.31 |
| 2 | Lauri Markkanen | PF | 16,475,454 | 25 | 66 | 25.6 | 0.640 | 5.3 | 72.00 |
| 3 | Ja Morant | PG | 12,119,440 | 23 | 61 | 26.2 | 0.557 | 6.1 | 69.18 |
| 4 | Anthony Edwards | SG | 10,733,400 | 21 | 79 | 24.6 | 0.564 | 4.0 | 64.25 |
| 5 | Desmond Bane | SG | 2,130,240 | 24 | 58 | 21.5 | 0.606 | 3.1 | 59.54 |

Zion Williamson's score consists of 50.667702 points from `pts`, 17.540793 from `ts_pct`, and 6.100000 from `ft`, totaling 74.308494 before display rounding. The reference ranges are 0.9–33.1 PTS, 0.351–0.780 TS%, and 0–10 FT. Comparing IDs `willizi01` and `markkla01` produces the same scores, with full-population ranks of 11 and 14 respectively.

Final verification: all 15 tests passed on Python 3.14.3 with Pandas 2.3.3. No agents or frontend were built.
