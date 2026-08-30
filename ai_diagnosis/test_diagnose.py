"""
Tests for the parts of diagnose.py that don't need an API key: the case
template loader, the JSON extractor, and the schema validator.

The brief requires prompts that *force* JSON output, so the validator is the
component that decides whether that requirement is actually being met at
runtime. These tests pin what it accepts and rejects.

Run with: python3 ai_diagnosis/test_diagnose.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from diagnose import (
    SchemaError,
    extract_json,
    format_case_as_user_message,
    load_case_template,
    validate_result,
)

VALID = {
    "case_id": "C05",
    "root_cause": "Default gateway on the PC does not match the router interface.",
    "confidence": "high",
    "evidence": "Default Gateway.................: 192.168.30.100 vs router 192.168.30.1",
    "osi_layer": "Layer 3",
    "next_command": "show ip interface brief | include 0/0/1.30",
    "fix_steps": ["Set PC4's default gateway to 192.168.30.1.", "Re-test connectivity."],
    "concept_tag": "Gateway",
}


def without(field):
    d = dict(VALID)
    d.pop(field)
    return d


def with_field(field, value):
    d = dict(VALID)
    d[field] = value
    return d


EXTRACT_TESTS = [
    ("bare json", json.dumps(VALID), True),
    ("markdown fenced", "```json\n" + json.dumps(VALID) + "\n```", True),
    ("unlabelled fence", "```\n" + json.dumps(VALID) + "\n```", True),
    ("prose wrapper", "Here is the diagnosis:\n" + json.dumps(VALID) + "\nHope that helps.", True),
    ("not json at all", "I could not determine the root cause.", False),
]

VALIDATE_TESTS = [
    ("valid object", VALID, None),
    ("missing root_cause", without("root_cause"), "missing required field"),
    ("missing fix_steps", without("fix_steps"), "missing required field"),
    ("fix_steps as string", with_field("fix_steps", "do the thing"), "should be list"),
    ("fix_steps empty", with_field("fix_steps", []), "must not be empty"),
    ("fix_steps of non-strings", with_field("fix_steps", [1, 2]), "must be a string"),
    ("confidence out of vocabulary", with_field("confidence", "very high"), "confidence must be one of"),
    ("concept_tag out of vocabulary", with_field("concept_tag", "Switching"), "concept_tag must be one of"),
    ("a bare list", [VALID], "expected a JSON object"),
]


def main():
    failures = 0

    for name, raw, should_parse in EXTRACT_TESTS:
        try:
            extract_json(raw)
            ok = should_parse
        except (json.JSONDecodeError, ValueError):
            ok = not should_parse
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}: extract_json -- {name}")

    for name, obj, want_error in VALIDATE_TESTS:
        try:
            validate_result(dict(obj) if isinstance(obj, dict) else obj, "C05")
            ok = want_error is None
            got = "accepted"
        except SchemaError as exc:
            ok = want_error is not None and want_error in str(exc)
            got = str(exc)
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}: validate_result -- {name}")
        if not ok:
            print(f"      want {want_error!r}, got {got!r}")

    # case_id is forced back to the case actually asked about
    fixed = validate_result(with_field("case_id", "C99"), "C05")
    ok = fixed["case_id"] == "C05"
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}: validate_result -- echoed case_id is corrected")

    # the template renders, and withholds the answer key
    template = load_case_template()
    rendered = format_case_as_user_message({
        "case_id": "C05", "symptom": "cannot reach anything outside its subnet",
        "topology_note": "R1 does inter-VLAN routing", "show_output": "PC4> ipconfig",
    }, template)
    ok = all(s in rendered for s in ("C05", "cannot reach anything", "PC4> ipconfig"))
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}: case template renders all evidence fields")

    ok = "expected_fault" not in template and "{severity}" not in template
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}: case template withholds expected_fault and severity")

    total = len(EXTRACT_TESTS) + len(VALIDATE_TESTS) + 3
    print()
    if failures:
        print(f"{failures} of {total} tests failed.")
        sys.exit(1)
    print(f"All {total} diagnose tests passed.")


if __name__ == "__main__":
    main()
