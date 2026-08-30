"""
Tests for llm_client.py against a local mock server.

These exercise the paths that only show up against a real provider mid-batch --
a 429, a rejected response_format, a renamed max_tokens parameter, a bad key --
without needing an API key or a network connection.

Run with: python3 ai_diagnosis/test_llm_client.py
"""

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from llm_client import LLMClient, LLMError

SCRIPT = []          # queue of (status, body_dict_or_str) the server will return
SEEN = []            # payloads the server received, for assertions


HEADERS = []         # request headers the server received, for assertions


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        HEADERS.append(dict(self.headers))
        SEEN.append(json.loads(self.rfile.read(length).decode()))
        status, body = SCRIPT.pop(0) if SCRIPT else (200, ok_body("{}"))
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if status == 429:
            self.send_header("Retry-After", "0")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


def ok_body(content):
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def err_body(message):
    return {"error": {"message": message, "type": "invalid_request_error"}}


def client(**kwargs):
    return LLMClient(api_key="test-key", base_url=BASE_URL, model="mock-model",
                     timeout=5, **kwargs)


def run(name, fn):
    SCRIPT.clear()
    SEEN.clear()
    HEADERS.clear()
    try:
        fn()
        print(f"PASS: {name}")
        return 0
    except AssertionError as exc:
        print(f"FAIL: {name}\n      {exc}")
        return 1
    except Exception as exc:
        print(f"FAIL: {name}\n      unexpected {type(exc).__name__}: {exc}")
        return 1


# ---------------------------------------------------------------- tests ---

def test_happy_path():
    SCRIPT.append((200, ok_body('{"root_cause": "x"}')))
    assert client().complete([{"role": "user", "content": "hi"}]) == '{"root_cause": "x"}'
    assert SEEN[0]["model"] == "mock-model", SEEN[0]
    assert SEEN[0]["messages"][0]["content"] == "hi"
    assert SEEN[0]["response_format"] == {"type": "json_object"}, "json mode should be on"


def test_sends_an_explicit_user_agent():
    """Cloudflare-fronted providers (Groq) reject urllib's default User-Agent
    with 403 'error code: 1010' before authentication ever runs."""
    SCRIPT.append((200, ok_body("ok")))
    client().complete([{"role": "user", "content": "hi"}])
    ua = HEADERS[0].get("User-Agent", "")
    assert ua, "no User-Agent header was sent"
    assert "Python-urllib" not in ua, f"urllib default UA leaked through: {ua!r}"
    assert HEADERS[0].get("Accept") == "application/json", HEADERS[0].get("Accept")
    assert HEADERS[0].get("Authorization") == "Bearer test-key"


def test_retries_429_then_succeeds():
    SCRIPT.extend([(429, err_body("slow down")), (200, ok_body("recovered"))])
    assert client().complete([{"role": "user", "content": "hi"}]) == "recovered"
    assert len(SEEN) == 2, f"expected 2 requests, got {len(SEEN)}"


def test_retries_500_then_succeeds():
    SCRIPT.extend([(503, err_body("upstream busy")), (200, ok_body("recovered"))])
    assert client().complete([{"role": "user", "content": "hi"}]) == "recovered"


def test_drops_json_mode_when_rejected():
    SCRIPT.extend([
        (400, err_body("response_format is not supported by this model")),
        (200, ok_body("plain")),
    ])
    c = client()
    assert c.complete([{"role": "user", "content": "hi"}]) == "plain"
    assert "response_format" in SEEN[0], "first attempt should have tried json mode"
    assert "response_format" not in SEEN[1], "retry should have dropped json mode"
    assert c.json_mode is False, "json_mode should stay off for the rest of the batch"


def test_drops_json_mode_on_validation_failure():
    """Groq accepts response_format then 400s with json_validate_failed when a
    reasoning model emits thinking alongside the JSON."""
    SCRIPT.extend([
        (400, {"error": {"message": "Failed to validate JSON. Please adjust your prompt. "
                                    "See 'failed_generation' for more details.",
                         "code": "json_validate_failed"}}),
        (200, ok_body('reasoning... {"ok": true}')),
    ])
    c = client()
    assert c.complete([{"role": "user", "content": "hi"}]) == 'reasoning... {"ok": true}'
    assert "response_format" in SEEN[0]
    assert "response_format" not in SEEN[1], "retry should have dropped json mode"
    assert c.json_mode is False


def test_switches_to_max_completion_tokens():
    SCRIPT.extend([
        (400, err_body("Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens'.")),
        (200, ok_body("ok")),
    ])
    c = client()
    assert c.complete([{"role": "user", "content": "hi"}]) == "ok"
    assert "max_tokens" in SEEN[0]
    assert "max_completion_tokens" in SEEN[1], SEEN[1]
    assert c.uses_max_tokens is False


def test_empty_content_from_reasoning_model_is_an_error():
    """A reasoning model that spends the whole budget thinking returns empty
    content with finish_reason 'length'. That must fail loudly, not look like
    a successful empty answer."""
    SCRIPT.append((200, {"choices": [{
        "finish_reason": "length",
        "message": {"role": "assistant", "content": "", "reasoning": "thinking..."},
    }]}))
    try:
        client().complete([{"role": "user", "content": "hi"}])
        raise AssertionError("empty content should have raised")
    except LLMError as exc:
        assert "no content" in str(exc), str(exc)
        assert "max_tokens" in str(exc), "error should say how to fix it"


def test_reasoning_effort_sent_when_configured():
    SCRIPT.append((200, ok_body("ok")))
    client(reasoning_effort="low").complete([{"role": "user", "content": "hi"}])
    assert SEEN[0].get("reasoning_effort") == "low", SEEN[0]


def test_reasoning_effort_dropped_if_rejected():
    SCRIPT.extend([
        (400, err_body("Unrecognized request argument supplied: reasoning_effort")),
        (200, ok_body("ok")),
    ])
    c = client(reasoning_effort="low")
    assert c.complete([{"role": "user", "content": "hi"}]) == "ok"
    assert "reasoning_effort" not in SEEN[1], SEEN[1]


def test_bad_key_is_not_retried_and_says_why():
    SCRIPT.append((401, err_body("Incorrect API key provided")))
    try:
        client().complete([{"role": "user", "content": "hi"}])
        raise AssertionError("should have raised")
    except LLMError as exc:
        assert exc.status == 401, exc.status
        assert "Incorrect API key provided" in str(exc), str(exc)
    assert len(SEEN) == 1, "auth failures must not be retried"


def test_gives_up_after_max_retries():
    SCRIPT.extend([(429, err_body("nope"))] * 3)
    c = client(max_retries=3)
    try:
        c.complete([{"role": "user", "content": "hi"}])
        raise AssertionError("should have raised")
    except LLMError as exc:
        assert exc.status == 429, exc.status
    assert len(SEEN) == 3, f"expected 3 attempts, got {len(SEEN)}"


def test_handles_content_as_parts_list():
    SCRIPT.append((200, {"choices": [{"message": {"content": [
        {"type": "text", "text": '{"a":'}, {"type": "text", "text": " 1}"}]}}]}))
    assert client().complete([{"role": "user", "content": "hi"}]) == '{"a": 1}'


def test_empty_choices_is_a_clear_error():
    SCRIPT.append((200, {"choices": []}))
    try:
        client().complete([{"role": "user", "content": "hi"}])
        raise AssertionError("should have raised")
    except LLMError as exc:
        assert "no choices" in str(exc), str(exc)


def test_missing_config_is_caught_before_any_request():
    for kwargs, expected in [
        ({"api_key": "", "base_url": "http://x", "model": "m"}, "LLM_API_KEY"),
        ({"api_key": "k", "base_url": "", "model": "m"}, "LLM_BASE_URL"),
        ({"api_key": "k", "base_url": "http://x", "model": ""}, "LLM_MODEL"),
    ]:
        try:
            LLMClient(**kwargs)
            raise AssertionError(f"should have raised for {expected}")
        except LLMError as exc:
            assert expected in str(exc), str(exc)


TESTS = [
    ("happy path sends model, messages and json mode", test_happy_path),
    ("explicit User-Agent is sent (Cloudflare 1010)", test_sends_an_explicit_user_agent),
    ("429 is retried, honouring Retry-After", test_retries_429_then_succeeds),
    ("503 is retried", test_retries_500_then_succeeds),
    ("rejected response_format is dropped and retried", test_drops_json_mode_when_rejected),
    ("json_validate_failed drops json mode and retries", test_drops_json_mode_on_validation_failure),
    ("renamed max_tokens is detected and retried", test_switches_to_max_completion_tokens),
    ("empty content from a reasoning model errors clearly", test_empty_content_from_reasoning_model_is_an_error),
    ("reasoning_effort is sent when configured", test_reasoning_effort_sent_when_configured),
    ("reasoning_effort is dropped if rejected", test_reasoning_effort_dropped_if_rejected),
    ("401 is not retried and reports the provider's reason", test_bad_key_is_not_retried_and_says_why),
    ("gives up after max_retries", test_gives_up_after_max_retries),
    ("content returned as parts list is joined", test_handles_content_as_parts_list),
    ("empty choices produces a clear error", test_empty_choices_is_a_clear_error),
    ("missing config is caught before any request", test_missing_config_is_caught_before_any_request),
]

if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 0), Handler)
    BASE_URL = f"http://127.0.0.1:{server.server_address[1]}/v1"
    threading.Thread(target=server.serve_forever, daemon=True).start()

    failures = sum(run(name, fn) for name, fn in TESTS)
    server.shutdown()

    print()
    if failures:
        print(f"{failures} of {len(TESTS)} tests failed.")
        sys.exit(1)
    print(f"All {len(TESTS)} llm_client tests passed.")
