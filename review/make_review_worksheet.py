"""
Builds review/review_log.csv as a blank worksheet for human review.

No script decides the outcome of a review. This writes one row per case with
everything a reviewer needs side by side and the judgement columns left empty:

    ai_root_cause      what the model actually said, from results.csv
    expected_fault     the answer key, from cases.csv
    ai_evidence        the evidence the model cited
    evidence_verdict   from verify_evidence.py
    answer_key_overlap from score_results.py
    review_priority    1 = check first (evidence flagged or low overlap)

    human_decision        <- you fill: Accepted | Edited | Rejected
    corrected_root_cause  <- you fill: blank if Accepted
    reviewer_notes        <- you fill: why the AI was wrong
    reviewer              <- you fill: your name

Rows are ordered priority first, so the likeliest corrections come up before
the routine ones. Any existing review_log.csv is backed up, never overwritten
in place.

Run with: python3 review/make_review_worksheet.py
"""

import csv
import json
import os
import shutil
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

COLUMNS = [
    "case_id", "concept_tag", "severity", "ai_confidence",
    "ai_root_cause", "human_decision", "corrected_root_cause",
    "reviewer_notes", "reviewer",
    # reference columns for the reviewer -- ignored by everything downstream
    "expected_fault", "ai_evidence", "evidence_verdict",
    "answer_key_overlap", "review_priority",
]

LOW_OVERLAP = 0.34


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    cases = {c["case_id"]: c for c in load_csv(os.path.join(ROOT, "cases", "cases.csv"))}
    results = {r["case_id"]: r for r in load_csv(os.path.join(ROOT, "ai_diagnosis", "results.csv"))}

    evidence = load_json(os.path.join(ROOT, "ai_diagnosis", "evidence_verification.json"))
    scores = load_json(os.path.join(ROOT, "ai_diagnosis", "scores.json"))
    if evidence is None or scores is None:
        print("Run these first, so the worksheet can flag what to check:")
        print("  python3 ai_diagnosis/verify_evidence.py")
        print("  python3 ai_diagnosis/score_results.py")
        raise SystemExit(1)

    ev_by_case = {c["case_id"]: c for c in evidence["cases"]}
    sc_by_case = {c["case_id"]: c for c in scores["cases"]}

    rows = []
    for case_id, case in cases.items():
        res = results.get(case_id)
        if not res:
            continue
        ev = ev_by_case.get(case_id, {})
        sc = sc_by_case.get(case_id, {})
        overlap = sc.get("answer_key_overlap", "")
        flagged = (ev.get("passes") is False) or (
            isinstance(overlap, float) and overlap < LOW_OVERLAP
        )
        rows.append({
            "case_id": case_id,
            "concept_tag": case["concept_tag"],
            "severity": case["severity"],
            "ai_confidence": res["confidence"],
            "ai_root_cause": res["root_cause"],
            "human_decision": "",
            "corrected_root_cause": "",
            "reviewer_notes": "",
            "reviewer": "",
            "expected_fault": case["expected_fault"],
            "ai_evidence": res["evidence"],
            "evidence_verdict": ev.get("identifier_verdict", ""),
            "answer_key_overlap": f"{overlap:.0%}" if isinstance(overlap, float) else "",
            "review_priority": "1" if flagged else "2",
        })

    rows.sort(key=lambda r: (r["review_priority"], int(r["case_id"][1:])))

    out = os.path.join(ROOT, "review", "review_log.csv")
    if os.path.exists(out):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = os.path.join(ROOT, "review", f"review_log_backup_{stamp}.csv")
        shutil.copy2(out, backup)
        print(f"Backed up previous review log to {os.path.basename(backup)}")

    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    priority = sum(1 for r in rows if r["review_priority"] == "1")
    print(f"\nWrote {out}")
    print(f"  {len(rows)} cases, {priority} flagged as priority 1 (check these first):")
    for r in rows:
        if r["review_priority"] == "1":
            why = []
            if r["evidence_verdict"] == "HALLUCINATED":
                why.append("evidence not grounded")
            if r["answer_key_overlap"]:
                why.append(f"overlap {r['answer_key_overlap']}")
            print(f"    {r['case_id']} [{r['concept_tag']}] -- {', '.join(why)}")
    print("\nNow fill in human_decision / corrected_root_cause / reviewer_notes / reviewer.")
    print("You need at least 5 Edited-or-Rejected, and at least one of each decision.")


if __name__ == "__main__":
    main()
