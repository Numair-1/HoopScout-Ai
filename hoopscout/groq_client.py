"""Small Groq adapter. Credentials and provider error bodies are never logged."""

import os
import re
from pathlib import Path

DEFAULT_MODEL = "openai/gpt-oss-20b"


def load_env():
    """Read only the two supported settings; no interpolation or execution."""
    path = Path(__file__).resolve().parents[1] / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, separator, value = line.strip().partition("=")
            if separator and name.strip() in {"GROQ_API_KEY", "GROQ_MODEL"}:
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                os.environ.setdefault(name.strip(), value)


class ServiceError(Exception):
    def __init__(self, code, details=None):
        self.code = code
        self.details = details or {}
        super().__init__(code)


def safe_error_details(error):
    """Redacted provider diagnostics and allowlisted numeric quota headers only."""
    body = getattr(error, "body", None)
    body = body.get("error", body) if isinstance(body, dict) else {}
    body = body if isinstance(body, dict) else {}
    details = {}
    for field in ("code", "type", "param", "message"):
        value = body.get(field)
        if isinstance(value, str):
            key = os.environ.get("GROQ_API_KEY", "")
            if key:
                value = value.replace(key, "[REDACTED]")
            details[field] = re.sub(r"gsk_[A-Za-z0-9_-]+", "[REDACTED]", value)[:1000]
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {}) or {}
    for name in ("retry-after", "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests",
                 "x-ratelimit-reset-requests", "x-ratelimit-limit-tokens",
                 "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens"):
        value = headers.get(name)
        # Quota headers should contain only durations/numbers, never arbitrary text.
        if isinstance(value, str) and re.fullmatch(r"[0-9. msdh:-]{1,80}", value):
            details[name] = value
    message = details.get("message", "").lower()
    if getattr(error, "status_code", None) == 429:
        details["limit_type"] = next((label for label, pattern in (
            ("input_tokens_per_minute", r"input tokens per minute|\bitpm\b"),
            ("output_tokens_per_minute", r"output tokens per minute|\botpm\b"),
            ("tokens_per_minute", r"tokens per minute|\btpm\b"),
            ("tokens_per_day", r"tokens per day|\btpd\b"),
            ("requests_per_minute", r"requests per minute|\brpm\b"),
            ("requests_per_day", r"requests per day|\brpd\b")) if re.search(pattern, message)), "unspecified")
    return details


class GroqClient:
    def __init__(self):
        self.usage = []
        try:
            load_env()
        except (OSError, UnicodeError):
            raise ServiceError("configuration_error") from None
        key = os.environ.get("GROQ_API_KEY", "").strip()
        if not key or key == "your_groq_api_key_here":
            raise ServiceError("missing_api_key")
        self.model = os.environ.get("GROQ_MODEL", DEFAULT_MODEL).strip()
        if not self.model or len(self.model) > 100:
            raise ServiceError("invalid_model")
        try:
            from groq import Groq
            self.client = Groq(api_key=key, max_retries=0, timeout=30.0,
                               base_url="https://api.groq.com")
        except ImportError:
            raise ServiceError("missing_groq_package") from None
        except Exception:
            raise ServiceError("configuration_error") from None

    def complete(self, role, system, payload, schema):
        import json
        try:
            options = {"reasoning_effort": "low"} if self.model.startswith("openai/gpt-oss-") else {}
            response = self.client.chat.completions.create(
                model=self.model, temperature=0, max_completion_tokens=1400,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": json.dumps(payload, allow_nan=False, separators=(",", ":"))}],
                response_format={"type": "json_schema", "json_schema": {
                    "name": role, "strict": True, "schema": schema}},
                **options,
            )
            usage = getattr(response, "usage", None)
            if usage is not None and hasattr(self, "usage"):
                self.usage.append({"agent": role, **{key: getattr(usage, key) for key in
                    ("prompt_tokens", "completion_tokens", "total_tokens") if type(getattr(usage, key, None)) is int}})
            choice = response.choices[0]
            if choice.finish_reason != "stop" or choice.message.tool_calls:
                raise ServiceError("invalid_response")
            return choice.message.content
        except ServiceError:
            raise
        except Exception as error:
            # Do not stringify exceptions: they can contain credentials or request bodies.
            status = getattr(error, "status_code", None)
            code = {429: "rate_limit", 401: "authentication", 403: "access_denied",
                    400: "model_or_request_error", 404: "model_or_request_error"}.get(status, "api_error")
            raise ServiceError(code, safe_error_details(error)) from None
