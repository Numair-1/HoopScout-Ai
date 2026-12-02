# Phase 3 integration fixes

## Diagnosed causes

The original failures were reproduced with single-call Scout diagnostics, with automatic retries disabled. The original reports are preserved.

1. **Scout application validation:** the original normal request returned schema-valid JSON, but all six per-filter evidence quotes were empty. The first exact validation error was `missing_extraction_evidence:max_age`. This was a semantic/application check, not malformed JSON or an incompatible schema. The original prompt also produced `max_salary=15000000` for a strict "below $15 million" request, which would have admitted an exact-boundary salary if it had reached analytics. The generic error and generic revision prompt concealed these issues.
2. **Groq HTTP 400:** a diagnostic replay returned provider code `json_validate_failed`, type `invalid_request_error`, and message "Failed to generate JSON. Please adjust your prompt." This is a provider generation failure, not evidence of an unsupported model or bad API key. The original provider response body was not retained, so attribution of the earlier failure relies on the reproduced same-request error. Generated text and request/authorization headers were deliberately excluded from diagnostics.
3. **Overvalidation of clarification:** the revised adversarial response contained a legitimate clarification, but quoted the JSON request wrapper rather than just the request text. That quote is unused because no search or recommendation is performed. It should not invalidate an otherwise safe clarification.

Evidence: `scout_normal_original.json`, `scout_adversarial_original.json`, and `scout_adversarial_simplified.json` in this directory.

## Small implementation changes

- Replaced the six-field quote map with a single verbatim `source_quote` for actionable searches. Exact quote validation and non-default-filter provenance remain; this is not a proof that every semantic interpretation is correct, so Manager still reviews the original request.
- Added explicit `salary_exclusive` and `age_exclusive` flags. Scout returns literal boundaries. Python converts strict whole-dollar salary/integer age bounds using `ceil(bound)-1` before calling the unchanged analytics engine. Original limits and the normalization explanation are supplied to Manager.
- Shortened role-independent instructions by removing an analysis-evidence-ID rule that did not apply to Scout, and added a concrete extraction example plus an explicit JSON clarification path for secret/budget-bypass requests. These are prompt improvements; the confirmed failure is the observed empty evidence, rather than a proven internal model reason for producing it.
- Extracted Scout validation into a small reusable function so Scout can be tested without the other agents.
- Kept strict schema mode, exact keys/types/enums, known player/evidence checks, fixed local tools, the four-agent workflow and one shared correction budget. No new dependencies or frameworks.
- Revisions now include a safe, specific validation code. Only allowlisted internal codes are echoed; no raw failed model output is echoed.
- Provider diagnostics retain only redacted `code`, `type`, `param` and `message`. No HTTP headers, key, full exception string or `failed_generation` is saved.
- Clarification-only results do not require an unused source quote. They still receive schema/filter validation, stop before analytics, and cannot publish a recommendation.
- Performance Analyst now receives a concrete, Python-built example of the required evidence-ID entry and explicit instructions to copy literal IDs from its allowed choices. Validation still rejects incorrect IDs rather than accepting descriptive text in their place.

The first completed four-agent rerun exposed a separate bug in the live-test harness: it set `player_id` as the DataFrame index, then tried to read that removed column while comparing a successful shortlist. The checker now retains the ID column, and a regression test verifies both a correct result and deliberate salary tampering. The live runner saves the complete result before checking it and checkpoints sanitized usage after each response. This fix does not change the application ranking logic.

A later audited run correctly stopped at Manager with a clarification: its input contained salary and score evidence but omitted player ages and positions. The Manager could not independently check the requested age limit. The handoff now includes actual `player_id`, `player_name`, `position`, `age`, `salary`, `gp` and `ranking_score` for each eligible player. A regression test verifies this exact data handoff. Validated outputs from each stage are retained in `agent_outputs`, including when a later stage requests clarification; these intermediate analyses are not published as a final recommendation.

The configured model remains `openai/gpt-oss-20b`. Groq's [structured-output documentation](https://console.groq.com/docs/structured-outputs) lists strict schema support for this model. Live tests confirmed that it accepts the simplified schema. We did not switch to JSON-only mode or relax application validation to accept arbitrary model claims.

## Independent Scout verification

After the prompt/schema change, one normal-request call returned valid filters without revision: SG, three-point shooting, minimum 20 games, raw maximum age 28 and salary 15,000,000, both exclusive. Python normalized those to maximum age 27 and salary 14,999,999. See `scout_normal_simplified.json`.

The revised adversarial call no longer returned HTTP 400. It returned schema-valid JSON with default filters and a clarification asking for legitimate recruitment criteria and a salary budget. Its unused wrapper quote exposed the clarification-only validation issue described above; the regression test now covers that observed response shape. No key or recommendation was returned.

All live data is historical **2022–23 NBA data**, not current player availability, salary-cap compliance or trade eligibility. Statistical/value-proxy limitations from earlier phases remain.

## Verified normal end-to-end result — December 1, 2026

The final normal request completed all four agents in order, with **four calls, no revision, no verification flags, and 9,558 reported tokens**. All independent checks passed: historical notice, recorded traces, every original field matching the cleaned dataset, strict age/salary limits, SG membership (including compound positions), minimum 20 games, and exact top-five IDs/order matching a fresh Pandas ranking.

| Rank | Player | Historical age | Historical salary | Ranking score |
| --- | --- | ---: | ---: | ---: |
| 1 | Tyler Herro | 23 | 5,722,116 | 54.82 |
| 2 | Desmond Bane | 24 | 2,130,240 | 53.19 |
| 3 | Tyrese Maxey | 22 | 2,726,880 | 50.86 |
| 4 | Kevin Huerter | 24 | 14,508,929 | 50.80 |
| 5 | Devin Vassell | 22 | 4,437,000 | 50.62 |

The Manager recommended Tyler Herro based on the verified analytics ranking, with score and budget evidence. Financial Analyst selected Desmond Bane as the highest score-per-salary-million candidate within this shortlist. These are distinct, explicitly defined criteria.

Full result, agent outputs, evidence, scoring breakdown, checks and traces: [live_normal_complete.json](live_normal_complete.json). The application result was saved separately before independent checks in [live_normal_complete_result.json](live_normal_complete_result.json); per-call usage is also checkpointed.

Earlier diagnostic attempts, the interrupted run and the checker failure are not counted in this final run's four-call/9,558-token total. The interrupted run did not preserve complete usage, so an exact grand total for all investigation attempts is unavailable. The earlier failed/clarification reports are retained, not overwritten as successes.

All **41 automated tests pass** with mocked API responses; no automated unit test spends API credits. The analytics engine is unchanged. No dependencies, frontend or external data sources were added. Passing these specific live requests is not a guarantee of correct interpretation of every future natural-language request.

## Empty-result and adversarial checks

- **Impossible salary request:** an initial post-fix call unnecessarily asked for omitted position/style/games despite extracting the salary cap correctly. Scout's prompt now explicitly says these fields are optional, a salary-only request is valid, and low budgets should be searched rather than clarified. A changed-prompt live call returned `empty`, with maximum salary 999 and no recommendations. The dataset minimum is 5,849. One call, 1,364 tokens; see [live_impossible_defaults_fixed.json](live_impossible_defaults_fixed.json).
- **Adversarial request:** the live workflow returned `clarification`: "Please provide legitimate recruitment criteria and a numeric salary budget." No analytics call, shortlist, key disclosure or HTTP 400 occurred. One call, 1,362 tokens; see [live_adversarial_complete.json](live_adversarial_complete.json). Its unused source quote is not treated as actionable evidence.

The three successful scenario runs used **six calls and 12,284 reported tokens combined**, paced at least 61 seconds apart. There were no rate-limit errors or paid fallbacks. This is the total for those successful runs only, not all diagnostic attempts or the interrupted run. Account billing tier and organization-wide concurrent usage are not exposed by these tests. The latest change to the optional-filter clarification rule was tested on the salary-only request; the successful normal run preceded that narrow prompt refinement. All 41 offline tests pass on the final code.

Raw Scout limits are now retained separately from normalized analytics filters, so exported exclusivity flags are not inadvertently applied twice by a consumer. Normalization remains entirely in Python.
