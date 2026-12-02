"""Single-call live Scout diagnostic, explicitly invoked; never auto-retries."""
import argparse
import json
import logging

from hoopscout.agents import BASE, SCOUT, SCOUT_PROMPT, redact, validate_scout
from hoopscout.data import ROOT, load_players
from hoopscout.groq_client import ServiceError
from tests.live_integration import MeasuredClient, REQUESTS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=REQUESTS)
    parser.add_argument("--label", default="diagnostic")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    client = MeasuredClient()
    report = {"scenario": args.scenario, "model": client.model}
    try:
        raw = client.complete("scout", BASE + " " + SCOUT_PROMPT,
                              {"request": REQUESTS[args.scenario]}, SCOUT)
        answer = json.loads(raw)
        # Structured recruitment output only; no headers or raw provider body.
        report["answer"] = answer
        report["normalized_filters"] = validate_scout(answer, REQUESTS[args.scenario], load_players())
        report["status"] = "validated"
    except ServiceError as error:
        report.update(status="api_error", error=error.code, details=error.details)
    except (ValueError, KeyError, TypeError) as error:
        report.update(status="validation_failed", validation_error=redact(str(error)))
    finally:
        report["calls"] = client.calls
        report = redact(report)
        (ROOT / "reports" / f"scout_{args.scenario}_{args.label}.json").write_text(
            json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
        print(json.dumps(report, indent=2, allow_nan=False))
        client.client.close()


if __name__ == "__main__":
    main()
