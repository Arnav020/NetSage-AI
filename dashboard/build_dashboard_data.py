"""
Aggregates cases.csv + ai_diagnosis/results.csv + review/review_log.csv into
summary statistics for the dashboard: counts by issue type (concept_tag),
counts by severity, AI confidence distribution, and the AI-vs-human
agreement rate (Accepted / total reviewed).

Also folds in, when they have been generated:
  ai_diagnosis/scores.json                -- accuracy + confidence calibration
  ai_diagnosis/evidence_verification.json -- evidence grounding checks

Run those two first for the full dashboard:
  python3 ai_diagnosis/verify_evidence.py
  python3 ai_diagnosis/score_results.py
  python3 dashboard/build_dashboard_data.py

Writes:
  dashboard/dashboard_summary.csv  -- flat summary table (spreadsheet-friendly)
  dashboard/dashboard_data.json    -- same data as JSON
  dashboard/dashboard.html         -- data re-injected into the embedded <script>
"""

import csv
import json
import os
import re
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_json(path):
    """Optional input -- returns None if the producing script hasn't been run."""
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def inject_into_html(html_path, payload):
    """Replace the contents of <script id="ns-data"> so the standalone HTML
    file always matches dashboard_data.json instead of drifting from it."""
    with open(html_path, encoding="utf-8") as f:
        html = f.read()
    pattern = re.compile(
        r'(<script id="ns-data" type="application/json">)(.*?)(</script>)',
        re.DOTALL,
    )
    if not pattern.search(html):
        print(f"WARNING: no <script id=\"ns-data\"> block found in {html_path}")
        return False
    new_html = pattern.sub(
        lambda m: m.group(1) + "\n" + json.dumps(payload) + "\n" + m.group(3),
        html,
        count=1,
    )
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(new_html)
    return True


def main():
    cases = load_csv(os.path.join(ROOT, "cases", "cases.csv"))
    review = load_csv(os.path.join(ROOT, "review", "review_log.csv"))
    scores = load_json(os.path.join(ROOT, "ai_diagnosis", "scores.json"))
    evidence = load_json(os.path.join(ROOT, "ai_diagnosis", "evidence_verification.json"))

    total_cases = len(cases)
    total_reviewed = len(review)

    by_concept = Counter(c["concept_tag"] for c in cases)
    by_severity = Counter(c["severity"] for c in cases)
    by_osi_layer = Counter(c["osi_layer"] for c in cases)

    decision_counts = Counter(r["human_decision"] for r in review)
    agreement_rate = decision_counts.get("Accepted", 0) / total_reviewed if total_reviewed else 0

    confidence_counts = Counter(r["ai_confidence"] for r in review)

    # decision breakdown per concept tag, for the stacked bar
    decision_by_concept = defaultdict(lambda: Counter())
    for r in review:
        decision_by_concept[r["concept_tag"]][r["human_decision"]] += 1

    # severity breakdown per decision, useful cross-check
    severity_by_decision = defaultdict(lambda: Counter())
    for r in review:
        severity_by_decision[r["human_decision"]][r["severity"]] += 1

    concept_order = ["VLAN", "Gateway", "DHCP", "DNS", "Routing", "ACL", "NAT", "Wireless"]
    severity_order = ["High", "Medium", "Low"]
    decision_order = ["Accepted", "Edited", "Rejected"]
    confidence_order = ["high", "medium", "low"]

    score_by_case = {c["case_id"]: c for c in (scores or {}).get("cases", [])}
    evidence_by_case = {c["case_id"]: c for c in (evidence or {}).get("cases", [])}

    cases_table = []
    for r in sorted(review, key=lambda r: int(r["case_id"][1:])):
        sc = score_by_case.get(r["case_id"], {})
        ev = evidence_by_case.get(r["case_id"], {})
        cases_table.append({
            "case_id": r["case_id"],
            "concept_tag": r["concept_tag"],
            "severity": r["severity"],
            "ai_confidence": r["ai_confidence"],
            "human_decision": r["human_decision"],
            "ai_root_cause": r["ai_root_cause"],
            "corrected_root_cause": r["corrected_root_cause"],
            "reviewer_notes": r["reviewer_notes"],
            "osi_correct": sc.get("osi_correct"),
            "answer_key_overlap": sc.get("answer_key_overlap"),
            "low_overlap": sc.get("low_overlap"),
            "quote_verdict": ev.get("quote_verdict", ""),
            "identifier_verdict": ev.get("identifier_verdict", ""),
            "evidence_passes": ev.get("passes"),
        })

    summary = {
        "total_cases": total_cases,
        "total_reviewed": total_reviewed,
        "agreement_rate": round(agreement_rate, 4),
        "by_concept": {k: by_concept.get(k, 0) for k in concept_order},
        "by_severity": {k: by_severity.get(k, 0) for k in severity_order},
        "by_osi_layer": dict(sorted(by_osi_layer.items())),
        "decision_counts": {k: decision_counts.get(k, 0) for k in decision_order},
        "confidence_counts": {k: confidence_counts.get(k, 0) for k in confidence_order},
        "decision_by_concept": {
            concept: {d: decision_by_concept[concept].get(d, 0) for d in decision_order}
            for concept in concept_order
        },
        "severity_by_decision": {
            d: {s: severity_by_decision[d].get(s, 0) for s in severity_order}
            for d in decision_order
        },
        "cases": cases_table,
    }

    if scores:
        summary["scoring"] = {
            "concept_accuracy": scores["overall"]["concept_accuracy"],
            "osi_accuracy": scores["overall"]["osi_accuracy"],
            "root_cause_score": scores["overall"]["root_cause_score"],
            "by_confidence": {
                k: {
                    "n": v["n"],
                    "accepted_rate": v["accepted_rate"],
                    "root_cause_score": v["root_cause_score"],
                    "osi_accuracy": v["osi_accuracy"],
                }
                for k, v in scores["by_confidence"].items()
            },
            "osi_confusion": scores["osi_confusion"],
            "answer_key_overlap": scores["overall"]["answer_key_overlap"],
            "answer_key_agreement": scores["answer_key_agreement"],
        }
    if evidence:
        summary["evidence"] = {
            "verbatim_quote_rate": evidence["verbatim_quote_rate"],
            "no_hallucinated_identifier_rate": evidence["no_hallucinated_identifier_rate"],
            "identifier_verdict_counts": evidence["identifier_verdict_counts"],
            "flagged_cases": [
                {"case_id": c["case_id"], "concept_tag": c["concept_tag"],
                 "hallucinated": c["hallucinated"], "evidence": c["evidence"]}
                for c in evidence["cases"] if not c["passes"]
            ],
        }

    # ---- write JSON for the HTML dashboard ----
    json_path = os.path.join(os.path.dirname(__file__), "dashboard_data.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # ---- write a flat CSV summary (spreadsheet-friendly deliverable) ----
    csv_path = os.path.join(os.path.dirname(__file__), "dashboard_summary.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "key", "value"])
        writer.writerow(["total_cases", "", total_cases])
        writer.writerow(["total_reviewed", "", total_reviewed])
        writer.writerow(["ai_human_agreement_rate", "", f"{agreement_rate:.2%}"])
        for k, v in summary["by_concept"].items():
            writer.writerow(["cases_by_concept_tag", k, v])
        for k, v in summary["by_severity"].items():
            writer.writerow(["cases_by_severity", k, v])
        for k, v in summary["by_osi_layer"].items():
            writer.writerow(["cases_by_osi_layer", k, v])
        for k, v in summary["decision_counts"].items():
            writer.writerow(["review_decision_counts", k, v])
        for k, v in summary["confidence_counts"].items():
            writer.writerow(["ai_confidence_counts", k, v])
        for concept, decisions in summary["decision_by_concept"].items():
            for d, v in decisions.items():
                writer.writerow(["decision_by_concept", f"{concept}/{d}", v])
        if scores:
            writer.writerow(["concept_tag_accuracy", "", f"{summary['scoring']['concept_accuracy']:.2%}"])
            writer.writerow(["osi_layer_accuracy", "", f"{summary['scoring']['osi_accuracy']:.2%}"])
            writer.writerow(["root_cause_score", "", f"{summary['scoring']['root_cause_score']:.2%}"])
            for k, v in summary["scoring"]["by_confidence"].items():
                writer.writerow(["calibration_accepted_rate_by_confidence",
                                 f"{k} (n={v['n']})", f"{v['accepted_rate']:.2%}"])
            writer.writerow(["answer_key_overlap_mean", "",
                             f"{summary['scoring']['answer_key_overlap']:.2%}"])
            aka = summary["scoring"]["answer_key_agreement"]
            writer.writerow(["answer_key_flagged_cases", "", "; ".join(aka["flagged_by_overlap"])])
            writer.writerow(["answer_key_flag_precision", "", f"{aka['precision']:.2%}"])
            writer.writerow(["answer_key_flag_recall", "", f"{aka['recall']:.2%}"])
        if evidence:
            writer.writerow(["evidence_verbatim_quote_rate", "",
                             f"{summary['evidence']['verbatim_quote_rate']:.2%}"])
            writer.writerow(["evidence_no_hallucinated_identifier_rate", "",
                             f"{summary['evidence']['no_hallucinated_identifier_rate']:.2%}"])
            for k, v in summary["evidence"]["identifier_verdict_counts"].items():
                writer.writerow(["evidence_identifier_verdict", k, v])

    # ---- keep the standalone HTML in sync with the JSON ----
    html_path = os.path.join(os.path.dirname(__file__), "dashboard.html")
    injected = inject_into_html(html_path, summary)

    print(f"Wrote {json_path}")
    print(f"Wrote {csv_path}")
    if injected:
        print(f"Wrote {html_path} (data re-injected)")
    if not scores:
        print("NOTE: ai_diagnosis/scores.json missing -- run score_results.py for calibration panels.")
    if not evidence:
        print("NOTE: ai_diagnosis/evidence_verification.json missing -- run verify_evidence.py.")


if __name__ == "__main__":
    main()
