# Dashboard and reliability upgrade

## Rate-limit diagnosis

The reported Cloud failure was `rate_limit` with a generic UI message. The adapter maps HTTP 429 to that code, but the displayed message does not distinguish TPM, TPD, RPM or RPD. No exact quota or retry time can be recovered from that message, and no new live API call was made to provoke another failure. Future failures expose redacted provider diagnostics and allowlisted numeric quota headers. Quota type is classified only when stated by the provider; otherwise it is `unspecified`. See [Groq rate limits](https://console.groq.com/docs/rate-limits) for the different limits and response headers.

## Reliability changes

- Compact agent evidence retains decision-relevant statistics and references while removing repeated labels and normalization metadata from transport. Exact calculations and full breakdowns remain local. A mocked four-call fixture decreased serialized user-payload characters from 18,341 to 8,722 (52.4%). This is a character measurement, not a measured token reduction.
- Completion ceiling decreased from 2,200 to 1,400 tokens per call; GPT OSS requests use low reasoning effort. Successful API responses record token counts. Four specialized agents, strict output validation, deterministic calculations, one bounded revision, injection protections and human approval remain in place.
- Session reuse of successful identical requests, a shared process lock and cooldown reduce duplicate API usage. These are not organization-wide quota enforcement or a guarantee against 429 responses.
- Local analytics fallback requires explicit manual filters and fresh human approval. It does not interpret natural language or fabricate AI findings. The local explorer never calls Groq.

## Interface and data

Dark navy dashboard with three workspaces, player profile cards, actual PPG/RPG/APG/3P%, salary-versus-score chart and radar comparison. Radar values are observed-stat percentiles within the minimum-games cohort, not player ability ratings; missing values remain gaps. Historical 2022–23 and defensive-proxy limitations remain visible.

## Shooting-data check

Public candidates exist: [2022–23 play-by-play](https://github.com/brendanwilliam/nbaplays_2022-2023) and [season shot archives](https://github.com/DomSamangy/NBA_Shots_04_25). The former documents abbreviated player names and legacy coordinates; the latter's reuse license was not confirmed. Neither was validated against this project's player identifiers, coordinate conventions and shot outcomes. Heatmaps were deferred to prioritize the presentation and reliability. No shot locations or shooting efficiencies were invented or imported.

## Verification

All 50 automated tests passed with mocked API responses, including existing analytics/agent tests and new local fallback, approval, explorer, cooldown, cache, safe diagnostics and missing-radar-value checks. No API credits were consumed. Browser inspection confirmed dashboard, explorer, tables and profile cards render locally. Live Groq behavior under the reduced completion budget and the subsequent Cloud rebuild remain unverified.
