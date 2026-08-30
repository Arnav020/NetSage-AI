"""
Runs the NetSage AI diagnose prompt (prompts/diagnose_prompt.md) against
every case in cases/cases.csv using the Claude API, and writes structured
results to ai_diagnosis/results.csv and ai_diagnosis/results.json.

Talks to any provider with an OpenAI-compatible /chat/completions endpoint
(OpenAI, Google Gemini, OpenRouter, Groq, DeepSeek, Together, Mistral, local
Ollama, ...) through ai_diagnosis/llm_client.py. No third-party packages are
required -- the client is standard library only.

Requires three environment variables (see README for per-provider values):
    export LLM_API_KEY=...
    export LLM_BASE_URL=https://api.openai.com/v1
    export LLM_MODEL=gpt-4o-mini

Usage:
    python3 diagnose.py --check        # one tiny call to verify the config
    python3 diagnose.py --case-id C05  # single case, prints to stdout only
    python3 diagnose.py                # all cases -> results.csv + results.json

Note: this repo ships with ai_diagnosis/results.csv already populated (one
diagnosis per case) so the rest of the pipeline -- human review, the
dashboard, the responsible AI log -- can be reviewed and demoed without an
API key. Re-run this script with a real key to regenerate results.csv from
scratch, e.g. after editing the prompt or the case dataset.
"""

import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from llm_client import LLMClient, LLMError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT_PATH = os.path.join(ROOT, "prompts", "diagnose_prompt.md")
TEMPLATE_PATH = os.path.join(ROOT, "prompts", "case_template.md")
CASES_PATH = os.path.join(ROOT, "cases", "cases.csv")
RESULTS_CSV = os.path.join(os.path.dirname(__file__), "results.csv")
RESULTS_JSON = os.path.join(os.path.dirname(__file__), "results.json")
FAILURES_JSON = os.path.join(os.path.dirname(__file__), "diagnose_failures.json")

RESULT_FIELDS = [
    "case_id", "root_cause", "confidence", "evidence",
    "osi_layer", "next_command", "fix_steps", "concept_tag",
]

# The prompt promises strict JSON in this shape. Anything else is a prompt
# failure worth counting, not something to paper over downstream.
REQUIRED_FIELDS = {
    "case_id": str,
    "root_cause": str,
    "confidence": str,
    "evidence": str,
    "osi_layer": str,
    "next_command": str,
    "fix_steps": list,
    "concept_tag": str,
}
VALID_CONFIDENCE = {"low", "medium", "high"}
# Generous: reasoning models spend part of this budget thinking before they
# write the JSON, and a truncated response fails schema validation.
MAX_RESPONSE_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "4000"))
VALID_CONCEPTS = {"VLAN", "Gateway", "DHCP", "DNS", "Routing", "ACL", "NAT", "Wireless"}


class SchemaError(ValueError):
    """The model returned JSON that does not match the promised schema."""


def validate_result(obj, case_id):
    """Raises SchemaError describing the first problem found, so the retry can
    quote it back to the model."""
    if not isinstance(obj, dict):
        raise SchemaError(f"expected a JSON object, got {type(obj).__name__}")

    missing = [f for f in REQUIRED_FIELDS if f not in obj]
    if missing:
        raise SchemaError(f"missing required field(s): {', '.join(missing)}")

    for field, expected_type in REQUIRED_FIELDS.items():
        if not isinstance(obj[field], expected_type):
            raise SchemaError(
                f"field '{field}' should be {expected_type.__name__}, "
                f"got {type(obj[field]).__name__}"
            )

    if obj["confidence"].strip().lower() not in VALID_CONFIDENCE:
        raise SchemaError(
            f"confidence must be one of {sorted(VALID_CONFIDENCE)}, got {obj['confidence']!r}"
        )
    if obj["concept_tag"].strip() not in VALID_CONCEPTS:
        raise SchemaError(
            f"concept_tag must be one of {sorted(VALID_CONCEPTS)}, got {obj['concept_tag']!r}"
        )
    if not obj["fix_steps"]:
        raise SchemaError("fix_steps must not be empty")
    if not all(isinstance(step, str) for step in obj["fix_steps"]):
        raise SchemaError("every entry in fix_steps must be a string")

    # The model sometimes echoes the wrong id when few-shot examples are in
    # context; the case we actually asked about is authoritative.
    obj["case_id"] = case_id
    return obj


def extract_json(raw_text):
    """Models occasionally wrap JSON in prose or a markdown fence despite being
    told not to. Strip the fence, then fall back to the outermost braces."""
    text = raw_text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)```$", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        return json.loads(text[start:end + 1])


def load_system_prompt_and_examples():
    """Parses prompts/diagnose_prompt.md and returns (system_prompt_text,
    list_of_(user_text, assistant_json_text) few-shot pairs)."""
    with open(PROMPT_PATH, encoding="utf-8") as f:
        text = f.read()

    system_block = re.search(
        r"## System Prompt\s*```\s*(.*?)```", text, re.S
    )
    if not system_block:
        raise RuntimeError("Could not find '## System Prompt' code block in diagnose_prompt.md")
    system_prompt = system_block.group(1).strip()

    examples_section = text.split("## Few-Shot Examples", 1)[1]
    pairs = []
    for match in re.finditer(
        r"\*\*Input:\*\*\s*```(.*?)```\s*\*\*Expected output:\*\*\s*```json\s*(.*?)```",
        examples_section,
        re.S,
    ):
        user_text, assistant_json = match.group(1).strip(), match.group(2).strip()
        pairs.append((user_text, assistant_json))
    return system_prompt, pairs


def load_case_template():
    """Reads the user-message format from prompts/case_template.md so the
    prompt library, not this script, owns what the model is shown."""
    with open(TEMPLATE_PATH, encoding="utf-8") as f:
        text = f.read()
    block = re.search(r"## Template\s*```\s*(.*?)```", text, re.S)
    if not block:
        raise RuntimeError("Could not find '## Template' code block in case_template.md")
    return block.group(1).strip()


def format_case_as_user_message(case: dict, template: str) -> str:
    return template.format(
        case_id=case["case_id"],
        symptom=case["symptom"],
        topology_note=case["topology_note"],
        show_output=case["show_output"],
    )


def load_cases():
    with open(CASES_PATH, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def diagnose_case(client, system_prompt, few_shot, case, template):
    """Returns (result, attempts, error). One retry: a malformed response is
    sent back to the model with the specific complaint, which recovers most
    schema slips. Never raises -- a case that fails twice is recorded as a
    failure so the other 31 still complete."""
    base_messages = [{"role": "system", "content": system_prompt}]
    for user_text, assistant_json in few_shot:
        base_messages.append({"role": "user", "content": user_text})
        base_messages.append({"role": "assistant", "content": assistant_json})
    base_messages.append({"role": "user", "content": format_case_as_user_message(case, template)})

    messages = list(base_messages)
    last_error = None

    for attempt in (1, 2):
        try:
            raw_text = client.complete(messages, max_tokens=MAX_RESPONSE_TOKENS)
        except LLMError as exc:
            last_error = f"API error: {exc}"
            if attempt == 2:
                return None, attempt, last_error
            continue

        try:
            return validate_result(extract_json(raw_text), case["case_id"]), attempt, None
        except (json.JSONDecodeError, SchemaError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt == 2:
                break
            # Quote the failure back so the retry is corrective, not a re-roll.
            messages = base_messages + [
                {"role": "assistant", "content": raw_text},
                {"role": "user", "content":
                    f"That response was not valid against the required schema ({last_error}). "
                    f"Reply again with ONLY the JSON object, no prose and no markdown fence."},
            ]

    return None, 2, last_error


def main():
    parser = argparse.ArgumentParser(
        description="Diagnose NetSage AI cases with any OpenAI-compatible LLM provider."
    )
    parser.add_argument("--case-id", help="Diagnose a single case and print JSON to stdout")
    parser.add_argument("--list-models", action="store_true",
                        help="List the model ids your key can access, then exit")
    parser.add_argument("--check", action="store_true",
                        help="Make one tiny call to verify LLM_API_KEY / LLM_BASE_URL / LLM_MODEL")
    parser.add_argument("--model", default=None,
                        help="Override LLM_MODEL for this run")
    args = parser.parse_args()

    missing = [v for v in ("LLM_API_KEY", "LLM_BASE_URL") if not os.environ.get(v)]
    if not args.model and not os.environ.get("LLM_MODEL"):
        missing.append("LLM_MODEL")
    if missing:
        print(f"Missing environment variable(s): {', '.join(missing)}", file=sys.stderr)
        print("\nSet them for your provider, for example (OpenAI):", file=sys.stderr)
        print("  export LLM_API_KEY=sk-...", file=sys.stderr)
        print("  export LLM_BASE_URL=https://api.openai.com/v1", file=sys.stderr)
        print("  export LLM_MODEL=gpt-4o-mini", file=sys.stderr)
        print("\nSee the README for other providers.", file=sys.stderr)
        sys.exit(1)

    try:
        client = LLMClient.from_env(model=args.model)
    except LLMError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    if args.list_models:
        try:
            models = client.list_models()
        except LLMError as exc:
            print(str(exc), file=sys.stderr)
            sys.exit(1)
        if not models:
            print("The provider returned no models.", file=sys.stderr)
            sys.exit(1)
        print(f"{len(models)} model(s) available at {client.base_url}:", file=sys.stderr)
        for model_id in models:
            print(f"  {model_id}")
        print(f"\nPick one, then:  export LLM_MODEL=<id>", file=sys.stderr)
        return

    if args.check:
        print(f"base_url: {client.base_url}", file=sys.stderr)
        print(f"model:    {client.model}", file=sys.stderr)
        try:
            reply = client.check()
        except LLMError as exc:
            print(f"\nFAILED: {exc}", file=sys.stderr)
            sys.exit(1)
        print(f"\nOK -- provider replied: {reply.strip()[:200]}", file=sys.stderr)
        return

    system_prompt, few_shot = load_system_prompt_and_examples()
    template = load_case_template()
    cases = load_cases()

    if args.case_id:
        case = next((c for c in cases if c["case_id"] == args.case_id), None)
        if not case:
            print(f"No case with id {args.case_id}", file=sys.stderr)
            sys.exit(1)
        result, attempts, error = diagnose_case(
            client, system_prompt, few_shot, case, template
        )
        if result is None:
            print(f"{args.case_id} failed after {attempts} attempts: {error}", file=sys.stderr)
            sys.exit(1)
        print(json.dumps(result, indent=2))
        return

    results = []
    failures = []
    retried = 0
    for case in cases:
        print(f"Diagnosing {case['case_id']}...", file=sys.stderr)
        result, attempts, error = diagnose_case(
            client, system_prompt, few_shot, case, template
        )
        if attempts > 1:
            retried += 1
        if result is None:
            print(f"  FAILED after {attempts} attempts: {error}", file=sys.stderr)
            failures.append({"case_id": case["case_id"], "attempts": attempts, "error": error})
            continue
        results.append(result)

    with open(RESULTS_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    with open(RESULTS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        for r in results:
            row = dict(r)
            row["fix_steps"] = " | ".join(row.get("fix_steps", []))
            writer.writerow(row)

    print(f"Wrote {len(results)} results to {RESULTS_CSV} and {RESULTS_JSON}", file=sys.stderr)

    # The schema-failure rate is itself a result: it says how reliably the
    # prompt forces valid JSON, which is one of the brief's requirements.
    total = len(cases)
    print(f"Schema valid first try: {total - retried - len(failures)}/{total}", file=sys.stderr)
    print(f"Recovered on retry:     {retried - len(failures)}/{total}", file=sys.stderr)
    print(f"Failed after retry:     {len(failures)}/{total}", file=sys.stderr)
    if failures:
        with open(FAILURES_JSON, "w", encoding="utf-8") as f:
            json.dump(failures, f, indent=2)
        print(f"Wrote failure detail to {FAILURES_JSON}", file=sys.stderr)
        print("WARNING: results.csv is incomplete -- re-run to fill the gaps.", file=sys.stderr)


if __name__ == "__main__":
    main()
