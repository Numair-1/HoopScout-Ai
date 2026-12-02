# HoopScout AI

University Agentic AI project for NBA scouting and recruitment. **Phases 1–4:** dataset preparation, explainable analytics, a four-agent Groq workflow, and a Streamlit recruitment interface. All data is historical **2022–23 NBA data**.

## Launch the app

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Use natural language or manual filters, review the prepared request, approve it, then run recruitment. Results include the top five players, comparison, performance-versus-salary chart, agent findings and execution traces. Review or comparison changes do not call Groq. See [local setup and Streamlit Cloud deployment](DEPLOYMENT.md) for installation and private API-key configuration.

The dark dashboard also includes **Local analytics (no API)** with approved manual filters and an API-free **Player explorer** with profile cards and radar comparisons. AI requests use compact evidence, session reuse and cooldown protection. See the [upgrade report](reports/dashboard_upgrade.md) for verification and limitations.

## Structure

```text
archive.zip                  Original supplied archive (unchanged)
app.py                       Streamlit UI with human approval before execution
.streamlit/config.toml       Minimal theme and safe server error display
DEPLOYMENT.md                Local launch and Streamlit Cloud instructions
data/raw/                    Extracted original CSVs (unchanged)
data/processed/players.csv   Analysis table: 467 players, 53 columns
hoopscout/data.py             Pandas preparation, validation and loading
hoopscout/analytics.py        Filters, weighted style rankings and comparison
hoopscout/agents.py           Scout, performance, financial and manager workflow
hoopscout/groq_client.py      Configurable Groq adapter and sanitized API errors
.env.example                 Credential/model configuration template
reports/data_quality.json    Generated counts, column mapping and quality checks
reports/phase1.md             Findings, column guide and limitations
reports/phase2.md             Scoring rules, API examples and limitations
reports/phase3.md             Agent workflow, setup, verification and limitations
tests/test_data.py            Offline integration tests
tests/test_analytics.py       Ranking, filtering and edge-case tests
tests/test_agents.py          Mocked agents and Groq transport tests
requirements.txt             Required stack, including later-phase dependencies
```

## Run locally (PowerShell, from the project root)

Python 3.14.3 and Pandas 2.3.3 were used for validation. A virtual environment is already created locally; it is excluded from Git.

```powershell
python -m venv .venv
# Phases 1 and 2 only need Pandas:
.\.venv\Scripts\python.exe -m pip install pandas==2.3.3
# Phase 3 and its mocked SDK transport tests also need Groq:
.\.venv\Scripts\python.exe -m pip install groq==1.7.0
.\.venv\Scripts\python.exe -m hoopscout.data
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
# Install the full planned stack when needed:
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Preparation extracts the expected files only when absent, validates agreement between sources, removes exported index columns and exact duplicate records, normalizes column names, joins the player ID one-to-one, adds the historical season, and saves CSV plus a JSON audit. Conflicting shared values, ambiguous player names, unmatched player sets or invalid required values stop preparation. Existing raw files are never overwritten. Generated outputs are reproducible and can be regenerated with the same command.

```python
from hoopscout.data import load_players

players = load_players()  # resolves data relative to the package, not the working directory
print(players[["player_name", "salary", "age", "position", "pts"]].head())
```

Phases 1 and 2 run locally without API keys. Agent execution uses a Groq Free Plan account; automated tests use mocks and consume no API credits. Streamlit and Plotly power the frontend. Do not commit credentials; `.env` files and Streamlit secrets are ignored.

## Rank and compare players

```python
from hoopscout.analytics import rank_players, compare_players
from hoopscout.data import load_players

players = load_players()
result = rank_players(players, "scoring", position=["PG", "SG"],
                      max_salary=20_000_000, max_age=30, min_games=20)
print(result.message)
print(result.players)     # Top five, all original columns, rank and ranking_score
print(result.breakdown)   # Raw metric, bounds, weight, normalized value, contribution
print(result.unscored)    # Eligible players excluded due to missing style metrics

comparison = compare_players(players, ["curryst01", "lillada01"], "three-point shooting")
print(comparison.players)
```

See [Phase 2 scoring documentation](reports/phase2.md) for the six styles, exact formulas, error handling and limitations. Tests run with the same unittest command above.

## Run the four agents

Copy `.env.example` to `.env` only if you do not already have one, and privately set `GROQ_API_KEY` to your Groq key. Keep the account on the Free Plan. The default configurable model is `openai/gpt-oss-20b`.

With the existing Python 3.14 environment:

```powershell
.\.venv\Scripts\python.exe -m hoopscout.agents
```

Example request: `Find scoring players with salary at most 20000000, age at most 30 and at least 20 games.`

The command prints structured JSON: status, interpreted filters, evidence-backed recommendations and execution traces. If clarification is requested, submit a revised complete request on the next run. The package reads GROQ_API_KEY and GROQ_MODEL from the project's `.env` file without executing its contents. Existing environment variables take precedence.

See [Phase 3 setup and workflow](reports/phase3.md) and [integration fixes and verified live results](reports/phase3_integration_fixes.md). Live tests now cover a verified four-agent shortlist, an empty low-budget search and safe adversarial clarification. Automated unit tests remain offline mocks. Earlier failed runs are preserved in the reports directory.

The first Pandas installation (3.1.2) encountered a Windows application-control binary import error. The pinned Pandas 2.3.3 release imports successfully and passes the tests without changing Windows security settings.
