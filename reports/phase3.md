# Phase 3: bounded multi-agent recruitment workflow

## Scope and architecture

Four specialized Groq agent calls are orchestrated sequentially in `hoopscout/agents.py`. They share the tested Pandas ranking engine, not an agent framework, database, code interpreter or unrestricted tool router. The output is structured JSON, with all original shortlist statistics, score breakdowns and a Python-generated evidence catalogue. No frontend is included. Every result identifies the dataset as historical **2022–23 NBA data**.

1. **Scout:** extracts position(s), individual salary cap, maximum age, minimum games and one playing style. Actionable non-default filters require one verbatim `source_quote` from the request. Omitted fields default to unrestricted position/salary/age, 20 games and balanced performance. Explicit exclusivity flags let Python convert strict salary/age boundaries to inclusive integer bounds. Ambiguous terms such as cheap/young, unsupported requirements, conflicting constraints and instruction-bypass requests trigger clarification. Clarification-only results do not require an unused quote and stop before analytics. Validated filters invoke the existing `rank_players` function, returning at most five players. Compound positions work as in Phase 2.
2. **Performance Analyst:** selects evidence for each player's strongest and weakest normalized style component and overall suitability. Evidence contains actual raw statistics, weights, reference bounds, normalized values, contribution, score and games played. Strength/weakness are explicitly relative within the selected style, not absolute claims about skill. Tied components can provide multiple selectable evidence IDs.
3. **Financial Analyst:** examines Python-calculated salary, budget headroom and score per salary million. It selects the calculated highest-ratio value candidate within the shortlist. No budget means affordability is unknown, not unlimited purchasing power. Zero salary has no ratio and cannot win the value comparison. Neither the agent nor the result claims NBA salary-cap or trade eligibility.
4. **Recruitment Manager:** receives the original request, extracted filters, both analyst reports, evidence and verification flags. It reviews requirement interpretation and conflicts. Python independently rechecks eligibility, exact shortlist ordering, recommended player and supporting citations. The final recommendation is the highest-ranked eligible player; the manager cannot change ranking arithmetic or substitute a player. Unresolved semantic conflicts request clarification and withhold a final shortlist.

Agent analysis is deliberately constrained to selecting evidence IDs rather than generating unrestricted scouting prose. The catalogue supplies readable interpretations and numeric evidence. This limits creativity but makes every published analytical claim verifiable. Final recommendation includes a deterministic explanation and supporting references; financial value choice remains separate from the score-first recommendation.

## Structured output and bounded verification

Each role has an exact JSON Schema sent with Groq `strict: true`. The application independently validates JSON types, exact fields, enum values, response lengths, player coverage and allowed evidence references. Unknown keys (including proposed executable tools), players and facts are rejected. Number calculations never come from the model.

One revision attempt is shared by the ENTIRE run, not one per agent. A malformed, truncated or unverifiable response gets one correction call if the shared budget remains. The rejected response is not echoed into the prompt. If another verification failure occurs, the run stops with `verification_failed` and no final recommendation. Semantic ambiguity can instead return a clarification question; it is not resolved by silently loosening constraints.

Normal nonempty run: **four API calls**; maximum: **five**. Clarification or empty data stops after Scout (two calls only if Scout needed the revision). SDK retries are disabled. API rate limits, authentication errors, transport/timeouts and model errors stop immediately with sanitized codes. Timeout is 30 seconds per request; output is limited to 2,200 completion tokens per call. Truncation can use the single revision and then fail safely. Each analyst receives only its relevant evidence subset.

Result statuses: `completed`, `clarification`, `empty`, `error`. A failed or unresolved run never publishes a final recommendation. Empty results include the analytics explanation and missing-metric exclusions. Users should revise the full request after clarification; there is no hidden conversation memory.

## Traces and security boundaries

Each trace event includes step, agent, action, status and decision. Scout's analytics call includes validated arguments. Events record agent calls, validation, revision, financial calculation, clarification and final recommendation. These are operational summaries, not private model reasoning. Trace flags retain rejected/unsupported output events even if the revision succeeds.

The system prompt treats user requests, dataset strings and other agent outputs as untrusted data. No tools are registered with Groq; local calls are fixed in application code. No `eval`, generated Python, shell commands, dynamic imports from model output, web access or arbitrary file operations are available to agents. Dataset files and model credentials are never placed in system instructions. Full exception text, headers and raw provider bodies are not logged. Only redacted diagnostic code/type/param/message fields are retained; failed generated text is excluded. The opt-in Scout diagnostic saves only redacted structured recruitment output. API keys stay in environment variables; returned strings redact the configured key and common `gsk_` tokens. Do not put secrets in recruitment requests or enable external SDK HTTP debug logging.

Prompt instructions alone cannot guarantee correct interpretation. The source quote verifies provenance, not whether every phrase was interpreted correctly. The Manager provides an additional semantic check, but callers should inspect returned filters; a small set of live tests is not a general extraction-accuracy benchmark. The deterministic controls ensure recommendations satisfy the EXTRACTED filters and calculated evidence. Statistical proxies still do not establish current player availability or real-world fit.

## API setup (PowerShell)

1. Use a Groq **Free Plan** account and create a key privately at [Groq API Keys](https://console.groq.com/keys). The application cannot detect your account billing plan. It does not enroll you in paid services or switch models automatically.
2. Install the Phase 3 dependency: `.\.venv\Scripts\python.exe -m pip install groq==1.7.0`. Pandas 2.3.3 remains required. The existing full `requirements.txt` also lists the future frontend libraries.
3. Copy `.env.example` to `.env` if it does not already exist. Edit it locally; never paste your key into source code, tests, commits or shared reports.

```dotenv
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-20b
```

4. Run with the existing Python virtual environment. The package loads the two supported settings from `.env`; existing environment variables take precedence:

```powershell
.\.venv\Scripts\python.exe -m hoopscout.agents
```

Or set environment variables through your environment/secret manager and call the Python API:

```python
from hoopscout.agents import RecruitmentSystem

result = RecruitmentSystem().run(
    "Find scoring players with salary at most 20000000, age at most 30 and at least 20 games."
)
print(result["status"])
print(result["trace"])
```

The default `openai/gpt-oss-20b` is listed in Groq's current [Free Plan limits](https://console.groq.com/docs/rate-limits) and [strict structured-output support](https://console.groq.com/docs/structured-outputs), checked November 30, 2026. Configure another model only if your free account supports it and it supports strict JSON Schema output. The older Llama defaults are inappropriate for this project because Groq documents their free/developer-tier retirement in its [deprecation notice](https://console.groq.com/docs/deprecations).

Free-tier token/request limits can interrupt a run, including a four-call workflow. Consult your account limits, wait after `rate_limit`, and rerun when available. There is no automatic retry loop, paid fallback or persistent cache. Missing credentials return `missing_api_key`; absent SDK returns `missing_groq_package`; other codes include `authentication`, `access_denied`, `model_or_request_error`, `api_error`, `configuration_error`, `invalid_request`, `invalid_dataset` and `verification_failed`. Raw provider errors are intentionally suppressed.

## Verification and remaining limitations

Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`. **41 tests pass**, including the earlier analytics/data tests and new regression coverage for strict boundaries, source quotes, clarification-only responses, private environment loading, safe provider diagnostics, the Manager eligibility-data handoff and the independent live-result checker. The suite also covers the four-agent sequence, numeric evidence and affordability, empty/missing data, zero salaries, bad extraction, invalid JSON, unsupported facts and tool fields, manager conflicts, ranking tampering, one shared revision, error handling, key redaction, untrusted input boundaries and an actual SDK request through a mocked HTTP transport. Discovered unit tests make no live API requests. `pip check` also passes. Live tests require an explicit invocation of `tests.diagnose_scout` or `tests.live_integration` and use the configured account.

The local tested environment uses Python 3.14.3, Pandas 2.3.3 and Groq SDK 1.7.0. Live integration failures were diagnosed and fixed; see [fixes and verified live results](phase3_integration_fixes.md). The normal workflow now completes all four live agents and passes independent dataset checks. Earlier failures remain documented in [the initial results](phase3_live_results.md). The supplied mocked example is labeled as such; it is not evidence of live-model behavior.

Score-per-salary ratios can overvalue small contracts and sample sizes, and are only comparisons within this historical shortlist. The source salary definition/provenance remains unconfirmed. Defense remains a box-score proxy, and statistical styles do not establish tactical fit. No injuries, contracts, cap rules, trade rules or current data are inferred.
