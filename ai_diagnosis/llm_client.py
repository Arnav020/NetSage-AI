"""
A minimal OpenAI-compatible chat client, standard library only.

Why not a vendor SDK: nearly every provider now exposes an OpenAI-compatible
`/chat/completions` endpoint, so one small client reaches all of them and you
switch providers by changing environment variables rather than code. It also
keeps this project installable with no `pip install` at all, which matches the
rest of the repo.

Configuration is entirely by environment variable:

    LLM_API_KEY     required -- your provider's API key
    LLM_BASE_URL    required -- the provider's OpenAI-compatible base URL
    LLM_MODEL       required -- the model id, exactly as that provider names it

See the README for the exact three values for each supported provider.

The client handles the things that actually break a 32-case batch run:
  - 429 and 5xx retried with exponential backoff, honouring Retry-After
  - `response_format: json_object` sent when supported, and automatically
    dropped and retried if the provider rejects the parameter OR accepts it and
    then fails validation because the model emitted reasoning alongside the JSON
  - `max_tokens` vs `max_completion_tokens`, which newer OpenAI reasoning
    models renamed -- detected from the error and retried
  - errors raised as one exception type carrying the provider's own message,
    so a bad key or a wrong model id says so plainly
  - an explicit User-Agent, without which Cloudflare-fronted providers (Groq
    among them) return 403 "error code: 1010" before authentication runs
"""

import json
import os
import random
import time
import urllib.error
import urllib.request

DEFAULT_TIMEOUT = 120
MAX_RETRIES = 4
RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 529}

# Several providers sit behind Cloudflare, which rejects urllib's default
# "Python-urllib/3.x" User-Agent as a bot signature -- an HTTP 403 with body
# "error code: 1010", before the request ever reaches authentication. Sending
# any honest, identifying User-Agent gets through.
USER_AGENT = "netsage-ai/1.0 (+https://github.com/netsage-ai; python-urllib)"


class LLMError(RuntimeError):
    """Any failure talking to the provider. `status` is None for transport errors."""

    def __init__(self, message, status=None, body=None):
        super().__init__(message)
        self.status = status
        self.body = body


class LLMClient:
    """One provider, one model. Call `.complete(messages)` for a text response."""

    def __init__(self, api_key, base_url, model, timeout=DEFAULT_TIMEOUT,
                 max_retries=MAX_RETRIES, json_mode=True, reasoning_effort=None):
        if not api_key:
            raise LLMError("No API key. Set LLM_API_KEY in your environment.")
        if not base_url:
            raise LLMError("No base URL. Set LLM_BASE_URL in your environment.")
        if not model:
            raise LLMError("No model. Set LLM_MODEL in your environment.")

        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        # Both of these flip to False permanently once a provider rejects them,
        # so a batch pays the discovery cost once rather than on every case.
        self.json_mode = json_mode
        self.uses_max_tokens = True
        # Reasoning models (gpt-oss, qwen3, o-series) spend max_tokens on
        # reasoning before writing any content. "low" leaves room for the answer.
        self.reasoning_effort = reasoning_effort
        self.supports_reasoning_effort = reasoning_effort is not None

    @classmethod
    def from_env(cls, model=None, **kwargs):
        kwargs.setdefault("reasoning_effort", os.environ.get("LLM_REASONING_EFFORT") or None)
        return cls(
            api_key=os.environ.get("LLM_API_KEY"),
            base_url=os.environ.get("LLM_BASE_URL"),
            model=model or os.environ.get("LLM_MODEL"),
            **kwargs,
        )

    # ------------------------------------------------------------------ #

    def _payload(self, messages, max_tokens, temperature):
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        # Newer OpenAI reasoning models renamed this parameter; the rest of the
        # ecosystem still uses max_tokens.
        payload["max_tokens" if self.uses_max_tokens else "max_completion_tokens"] = max_tokens
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        if self.supports_reasoning_effort and self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        return payload

    def list_models(self):
        """GET /models -- the ids this key can actually use. Providers that do
        not implement the endpoint raise LLMError with their own message."""
        request = urllib.request.Request(
            f"{self.base_url}/models",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise LLMError(
                f"HTTP {exc.code} from {self.base_url}/models: {self._provider_message(body)}",
                status=exc.code, body=body,
            ) from None
        except urllib.error.URLError as exc:
            raise LLMError(f"Could not reach {self.base_url}: {exc.reason}") from None

        entries = data.get("data", data if isinstance(data, list) else [])
        return sorted(
            str(m.get("id")) for m in entries
            if isinstance(m, dict) and m.get("id")
        )

    def _post(self, payload):
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def complete(self, messages, max_tokens=1500, temperature=0.0):
        """Send a chat completion and return the assistant's text.

        `messages` is the OpenAI shape: [{"role": "system"|"user"|"assistant",
        "content": "..."}]. Raises LLMError after retries are exhausted."""
        last_error = None

        for attempt in range(self.max_retries):
            try:
                data = self._post(self._payload(messages, max_tokens, temperature))
                return self._extract_text(data)

            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
                message = self._provider_message(body)
                lowered = (message + " " + body).lower()

                # Unsupported-parameter recoveries: fix the payload and retry
                # immediately without consuming backoff.
                if exc.code == 400 and self.json_mode and self._is_json_mode_failure(lowered):
                    self.json_mode = False
                    continue
                if exc.code == 400 and self.uses_max_tokens and "max_completion_tokens" in lowered:
                    self.uses_max_tokens = False
                    continue
                if exc.code == 400 and self.supports_reasoning_effort and "reasoning_effort" in lowered:
                    self.supports_reasoning_effort = False
                    continue

                if exc.code not in RETRY_STATUS or attempt == self.max_retries - 1:
                    raise LLMError(
                        f"HTTP {exc.code} from {self.base_url}: {message}",
                        status=exc.code, body=body,
                    ) from None

                last_error = LLMError(f"HTTP {exc.code}: {message}", status=exc.code, body=body)
                self._sleep(attempt, exc.headers.get("Retry-After"))

            except urllib.error.URLError as exc:
                if attempt == self.max_retries - 1:
                    raise LLMError(f"Could not reach {self.base_url}: {exc.reason}") from None
                last_error = LLMError(f"Connection error: {exc.reason}")
                self._sleep(attempt, None)

        raise last_error or LLMError("Request failed for an unknown reason.")

    # ------------------------------------------------------------------ #

    def _sleep(self, attempt, retry_after):
        if retry_after:
            try:
                time.sleep(min(float(retry_after), 60))
                return
            except (TypeError, ValueError):
                pass
        time.sleep(min(2 ** attempt + random.uniform(0, 1), 30))

    @staticmethod
    def _is_json_mode_failure(lowered):
        """Providers reject json_object mode in two different ways: some say the
        parameter is unsupported, others accept it and then fail validation
        because the model emitted reasoning alongside the JSON (Groq's
        json_validate_failed with reasoning models). Both are fixed by dropping
        the parameter -- extract_json() recovers the object from prose anyway."""
        return any(marker in lowered for marker in (
            "response_format",
            "json_validate_failed",
            "failed to validate json",
            "failed_generation",
            "json mode",
            "json_object",
        ))

    @staticmethod
    def _provider_message(body):
        """Providers nest the human-readable reason differently; try the common
        shapes before falling back to the raw body."""
        try:
            parsed = json.loads(body)
        except (json.JSONDecodeError, TypeError):
            return body[:400]
        if isinstance(parsed, dict):
            error = parsed.get("error")
            if isinstance(error, dict) and error.get("message"):
                return str(error["message"])
            if isinstance(error, str):
                return error
            if parsed.get("message"):
                return str(parsed["message"])
        return body[:400]

    @staticmethod
    def _extract_text(data):
        choices = data.get("choices")
        if not choices:
            raise LLMError(f"Response contained no choices: {json.dumps(data)[:400]}")
        choice = choices[0]
        message = choice.get("message") or {}
        content = message.get("content")

        # A few providers return content as a list of parts rather than a string.
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )

        if not content:
            # Reasoning models put their thinking in a separate field and only
            # then write content. If max_tokens ran out during reasoning, content
            # comes back empty with finish_reason "length" -- silently useless
            # unless it is called out.
            finish = choice.get("finish_reason")
            reasoning = message.get("reasoning") or message.get("reasoning_content")
            if finish == "length" or reasoning:
                raise LLMError(
                    "The model returned no content"
                    f" (finish_reason={finish!r})."
                    " This model spends max_tokens on reasoning before writing an"
                    " answer. Raise max_tokens, or set LLM_REASONING_EFFORT=low."
                )
            raise LLMError(f"Response contained no message content: {json.dumps(data)[:400]}")
        return content

    def check(self, max_tokens=2000):
        """One call to prove the key, base URL, and model id all work end to end.
        The budget is deliberately generous: reasoning models spend max_tokens on
        thinking first, so a small budget returns empty content and looks like a
        pass. Returns the model's reply so a caller can print it."""
        reply = self.complete(
            [{"role": "user", "content": 'Reply with exactly this JSON and nothing else: {"ok": true}'}],
            max_tokens=max_tokens,
        )
        if not reply.strip():
            raise LLMError("The model replied with empty text. Raise max_tokens or lower LLM_REASONING_EFFORT.")
        return reply
