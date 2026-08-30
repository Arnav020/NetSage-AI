"""
Writes review/review_briefing.md -- a read-through companion to review_log.csv.

For each case it puts the model's answer, the answer key, and the cited evidence
next to each other with the automated signals, so the reviewer spends their time
judging rather than cross-referencing three files.

It deliberately does NOT suggest a decision. The signals are measurements
(does the evidence appear in the inputs; how much of the expected fault's
vocabulary the answer reuses) and a low signal is a prompt to look closely, not
a verdict -- an answer can be correct in different words, or wrong in the right
ones. The Accepted / Edited / Rejected call is the reviewer's.

Run with: python3 review/make_briefing.py
"""

import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

VERDICT_NOTE = {
    "LITERAL": "every identifier quoted from the show output",
    "DERIVED": "identifiers computed from shown values (masks, ports, abbreviations)",
    "FROM_CONTEXT": "some identifiers came from the symptom/topology, not the show output",
    "ASSERTED_ABSENT": "claims something is missing -- check that it really is",
    "HALLUCINATED": "CITES SOMETHING THE MODEL WAS NEVER GIVEN",
}


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    cases = {c["case_id"]: c for c in load_csv(os.path.join(ROOT, "cases", "cases.csv"))}
    results = {r["case_id"]: r for r in load_csv(os.path.join(ROOT, "ai_diagnosis", "results.csv"))}
    ev = {c["case_id"]: c for c in load_json(os.path.join(ROOT, "ai_diagnosis", "evidence_verification.json"))["cases"]}
    sc = {c["case_id"]: c for c in load_json(os.path.join(ROOT, "ai_diagnosis", "scores.json"))["cases"]}

    order = sorted(cases, key=lambda c: int(c[1:]))
    priority = [c for c in order if ev.get(c, {}).get("passes") is False
                or (sc.get(c, {}).get("answer_key_overlap") or 1) < 0.34]

    out = [
        "# Review briefing",
        "",
        "Companion to `review/review_log.csv`. One section per case: what the model",
        "said, what the answer key says, and what it cited as evidence.",
        "",
        "The signals are measurements, not verdicts. **Overlap** is how much of the",
        "expected fault's distinctive vocabulary the model's root cause reuses — a low",
        "score can mean a wrong answer *or* a right answer in different words, so it",
        "marks cases to read carefully, nothing more. **Evidence** is whether every",
        "identifier the model cited actually appears in what it was given.",
        "",
        f"**Read these {len(priority)} first:** " + ", ".join(priority),
        "",
        "For each case ask: does the root cause name the same mechanism as the",
        "expected fault, and does the cited evidence support it? Then record",
        "Accepted / Edited / Rejected in the CSV, and write in your own words what",
        "the model missed.",
        "",
        "---",
        "",
    ]

    for case_id in order:
        case, res = cases[case_id], results.get(case_id)
        if not res:
            continue
        e, s = ev.get(case_id, {}), sc.get(case_id, {})
        overlap = s.get("answer_key_overlap")
        verdict = e.get("identifier_verdict", "")
        flag = " ⚑" if case_id in priority else ""

        out += [
            f"## {case_id} — {case['concept_tag']} / {case['severity']}{flag}",
            "",
            f"- **AI confidence:** {res['confidence']}   ",
            f"- **Overlap with answer key:** {overlap:.0%}" if isinstance(overlap, float) else "- **Overlap:** n/a",
            f"- **Evidence:** {verdict} — {VERDICT_NOTE.get(verdict, '')}",
        ]
        if e.get("hallucinated"):
            out.append(f"- **Not in any input:** `{', '.join(e['hallucinated'])}`")
        out += [
            f"- **OSI:** expected `{case['osi_layer']}`, model said `{res['osi_layer']}`"
            + ("" if s.get("osi_correct") else "  ← differs"),
            "",
            "**Symptom**  ",
            case["symptom"],
            "",
            "**Model's root cause**  ",
            res["root_cause"],
            "",
            "**Expected fault (answer key)**  ",
            case["expected_fault"],
            "",
            "**Evidence the model cited**  ",
            f"> {res['evidence']}",
            "",
            "**Show output it was given**",
            "",
            "```",
            case["show_output"].strip(),
            "```",
            "",
            "---",
            "",
        ]

    path = os.path.join(ROOT, "review", "review_briefing.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"Wrote {path}")
    print(f"  {len(order)} cases, {len(priority)} flagged to read first: {', '.join(priority)}")


if __name__ == "__main__":
    main()
