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
    """Only provider diagnostic fields, never headers, requests or generated text."""
    body = getattr(error, "body", None)
    if not isinstance(body, dict):
        return {}
    body = body.get("error", body)
    if not isinstance(body, dict):
        return {}
    details = {}
    for field in ("code", "type", "param", "message"):
        value = body.get(field)
        if isinstance(value, str):
            key = os.environ.get("GROQ_API_KEY", "")
            if key:
                value = value.replace(key, "[REDACTED]")
            details[field] = re.sub(r"gsk_[A-Za-z0-9_-]+", "[REDACTED]", value)[:1000]
    return details


class GroqClient:
    def __init__(self):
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
            response = self.client.chat.completions.create(
                model=self.model, temperature=0, max_completion_tokens=2200,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": json.dumps(payload, allow_nan=False)}],
                response_format={"type": "json_schema", "json_schema": {
                    "name": role, "strict": True, "schema": schema}},
            )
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
