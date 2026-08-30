"""
Scores ai_diagnosis/results.csv against the ground truth in cases/cases.csv and
the human decisions in review/review_log.csv.

Four things a bare agreement rate does not tell you:

  answer-key overlap -- the brief's step 4 asks that each AI response be
     compared with the known correct answer. `expected_fault` is free text, so
     exact matching is meaningless; instead the distinctive terms of the
     expected fault (identifiers, plus content words) are checked for presence
     in the AI's root_cause. It is a lexical proxy, not a semantic judgement --
     its job is to rank cases for human attention, and to be checked against
     the reviewer decisions rather than to replace them.


  classification accuracy -- concept_tag and osi_layer are exact-match fields
     present in both the case and the diagnosis, so they can be scored with no
     human judgement at all.

  calibration -- accuracy within each self-reported confidence bucket. A model
     that is right 95% of the time when it says "high" and 50% when it says
     "medium" is a usable tool; one that says "high" on everything is not,
     even at the same overall accuracy.

  cost of being wrong -- accuracy split by severity, so a high-severity miss
     is visible rather than averaged away.

Root-cause correctness uses the human reviewer as ground truth:
  Accepted = correct, Edited = partially correct (credited 0.5), Rejected = wrong.

Writes ai_diagnosis/scores.json and ai_diagnosis/scores.csv.
Run with: python3 ai_diagnosis/score_results.py

PROVENANCE: these metrics describe whatever is currently in results.csv, and the
report states which it is. Re-run diagnose.py and then this script whenever the
prompt or the case set changes, so the figures never describe stale output.
"""

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DECISION_CREDIT = {"Accepted": 1.0, "Edited": 0.5, "Rejected": 0.0}

# Words that carry no diagnostic signal -- present in almost every fault
# description, so their overlap says nothing about whether the answer matches.
STOPWORDS = {
    "the", "and", "for", "not", "その", "with", "that", "this", "from", "its",
    "into", "than", "then", "they", "them", "there", "have", "has", "had",
    "was", "were", "been", "being", "are", "is", "be", "so", "but", "all",
    "any", "can", "cannot", "does", "doesn", "will", "would", "should",
    "which", "while", "when", "what", "where", "who", "how", "why", "because",
    "since", "still", "even", "only", "also", "both", "each", "other",
    "another", "same", "such", "own", "very", "more", "most", "some", "no",
    "on", "in", "of", "to", "at", "by", "it", "as", "an", "or", "a",
    "traffic", "device", "network", "host", "hosts", "address", "addresses",
    "configured", "configuration", "config", "set", "shows", "show", "output",
    "likely", "actual", "actually", "instead", "never", "every", "real",
}
TOKEN_SPLIT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:\-]*")
LOW_OVERLAP = 0.34      # below this, the AI answer probably misses the key fact
CONFIDENCE_ORDER = ["high", "medium", "low"]
SEVERITY_ORDER = ["High", "Medium", "Low"]
CONCEPT_ORDER = ["VLAN", "Gateway", "DHCP", "DNS", "Routing", "ACL", "NAT", "Wireless"]


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pct(n, d):
    return round(n / d, 4) if d else 0.0


def key_terms(text):
    """The terms that make an expected fault specific: identifiers (IPs, VLAN
    ids, interfaces) plus content words. Everything generic is dropped, so the
    overlap measures the diagnosis and not the prose around it."""
    terms = set()
    for tok in TOKEN_SPLIT.findall(text.lower()):
        tok = tok.strip(".,;:'\"()[]")
        if not tok:
            continue
        if any(c.isdigit() for c in tok):     # identifier -- always distinctive
            terms.add(tok)
        elif len(tok) >= 4 and tok not in STOPWORDS:
            terms.add(tok)
    return terms


def answer_key_overlap(expected_fault, root_cause):
    """Fraction of the expected fault's key terms that appear in the AI's root
    cause. Returns (overlap, missed_terms)."""
    expected_terms = key_terms(expected_fault)
    if not expected_terms:
        return 1.0, []
    said = root_cause.lower()
    missed = sorted(t for t in expected_terms if t not in said)
    return round((len(expected_terms) - len(missed)) / len(expected_terms), 4), missed


def main():
    cases = {c["case_id"]: c for c in load_csv(os.path.join(ROOT, "cases", "cases.csv"))}
    results = {r["case_id"]: r for r in load_csv(os.path.join(ROOT, "ai_diagnosis", "results.csv"))}
    review = {r["case_id"]: r for r in load_csv(os.path.join(ROOT, "review", "review_log.csv"))}

    ev_path = os.path.join(ROOT, "ai_diagnosis", "evidence_verification.json")
    evidence = {}
    if os.path.exists(ev_path):
        with open(ev_path, encoding="utf-8") as f:
            evidence = {c["case_id"]: c for c in json.load(f)["cases"]}
    else:
        print("NOTE: run verify_evidence.py first to include evidence metrics.")

    # A review log written against an earlier set of diagnoses is worse than no
    # review log: every decision-derived metric below silently describes answers
    # the model never gave. Detect it by comparing what the reviewer recorded
    # seeing against what results.csv actually holds.
    stale_reviews = []
    for case_id, rev in review.items():
        res = results.get(case_id)
        if res and rev.get("ai_root_cause", "").strip() != res["root_cause"].strip():
            stale_reviews.append(case_id)
    review_is_stale = bool(stale_reviews)

    rows = []
    for case_id, case in sorted(cases.items(), key=lambda kv: int(kv[0][1:])):
        res = results.get(case_id)
        rev = review.get(case_id)
        if res is None:
            continue
        ev = evidence.get(case_id, {})
        decision = rev["human_decision"] if rev else ""
        overlap, missed = answer_key_overlap(case["expected_fault"], res["root_cause"])
        rows.append({
            "answer_key_overlap": overlap,
            "answer_key_missed_terms": missed,
            "low_overlap": overlap < LOW_OVERLAP,
            "case_id": case_id,
            "concept_tag_expected": case["concept_tag"],
            "concept_tag_ai": res["concept_tag"],
            "concept_correct": res["concept_tag"].strip() == case["concept_tag"].strip(),
            "osi_layer_expected": case["osi_layer"],
            "osi_layer_ai": res["osi_layer"],
            "osi_correct": res["osi_layer"].strip().lower() == case["osi_layer"].strip().lower(),
            "severity": case["severity"],
            "confidence": res["confidence"].strip().lower(),
            "human_decision": decision,
            "root_cause_credit": DECISION_CREDIT.get(decision, 0.0),
            "evidence_quoted": ev.get("quote_verdict") == "QUOTED",
            "evidence_passes": ev.get("passes"),
            "identifier_verdict": ev.get("identifier_verdict", ""),
        })

    total = len(rows)
    reviewed = [r for r in rows if r["human_decision"]]

    def bucket(rows_in):
        n = len(rows_in)
        return {
            "n": n,
            "concept_accuracy": pct(sum(r["concept_correct"] for r in rows_in), n),
            "osi_accuracy": pct(sum(r["osi_correct"] for r in rows_in), n),
            "root_cause_score": pct(sum(r["root_cause_credit"] for r in rows_in), n),
            "answer_key_overlap": round(
                sum(r["answer_key_overlap"] for r in rows_in) / n, 4) if n else 0.0,
            "accepted_rate": pct(sum(r["human_decision"] == "Accepted" for r in rows_in), n),
            "evidence_quote_rate": pct(sum(bool(r["evidence_quoted"]) for r in rows_in), n),
            "evidence_pass_rate": pct(sum(r["evidence_passes"] is True for r in rows_in), n),
        }

    by_confidence = {c: bucket([r for r in rows if r["confidence"] == c]) for c in CONFIDENCE_ORDER}
    by_severity = {s: bucket([r for r in rows if r["severity"] == s]) for s in SEVERITY_ORDER}
    by_concept = {c: bucket([r for r in rows if r["concept_tag_expected"] == c]) for c in CONCEPT_ORDER}

    # where the model puts a case when it gets the layer wrong
    osi_confusion = Counter(
        (r["osi_layer_expected"], r["osi_layer_ai"]) for r in rows if not r["osi_correct"]
    )

    # Does the lexical comparison agree with the humans? If the cases it flags
    # are the same cases the reviewers corrected, it is a usable triage signal.
    flagged = [r for r in rows if r["low_overlap"]]
    corrected = [r for r in rows if r["human_decision"] in ("Edited", "Rejected")]
    flagged_ids = {r["case_id"] for r in flagged}
    corrected_ids = {r["case_id"] for r in corrected}
    agreement = {
        "low_overlap_threshold": LOW_OVERLAP,
        "flagged_by_overlap": sorted(flagged_ids),
        "corrected_by_human": sorted(corrected_ids),
        "flagged_and_corrected": sorted(flagged_ids & corrected_ids),
        "flagged_but_accepted": sorted(flagged_ids - corrected_ids),
        "corrected_but_not_flagged": sorted(corrected_ids - flagged_ids),
        "precision": pct(len(flagged_ids & corrected_ids), len(flagged_ids)),
        "recall": pct(len(flagged_ids & corrected_ids), len(corrected_ids)),
    }

    # Only warn if results.csv actually IS the seeded set -- carrying that
    # caveat on real model output would understate the results.
    is_seeded = False
    try:
        sys.path.insert(0, os.path.join(ROOT, "ai_diagnosis"))
        from seed_results import RESULTS as SEEDED
        seeded_by_case = {r["case_id"]: r["root_cause"].strip() for r in SEEDED}
        matches = sum(
            1 for cid, res in results.items()
            if seeded_by_case.get(cid) == res["root_cause"].strip()
        )
        is_seeded = matches > len(results) / 2
    except Exception:
        pass

    overall = bucket(rows)
    overall["total_cases"] = total
    overall["total_reviewed"] = len(reviewed)

    # calibration gap: |stated confidence - observed accuracy|, high bucket only
    high = by_confidence["high"]
    overall["high_confidence_share"] = pct(high["n"], total)
    overall["high_confidence_accepted_rate"] = high["accepted_rate"]

    summary = {
        "provenance": "seed_results.py" if is_seeded else "live model run (diagnose.py)",
        "review_is_stale": review_is_stale,
        "stale_review_cases": sorted(stale_reviews, key=lambda c: int(c[1:])),
        "overall": overall,
        "answer_key_agreement": agreement,
        "by_confidence": by_confidence,
        "by_severity": by_severity,
        "by_concept": by_concept,
        "osi_confusion": [
            {"expected": k[0], "predicted": k[1], "count": v}
            for k, v in sorted(osi_confusion.items(), key=lambda kv: -kv[1])
        ],
        "cases": rows,
    }

    out_json = os.path.join(os.path.dirname(__file__), "scores.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    out_csv = os.path.join(os.path.dirname(__file__), "scores.csv")
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "concept_expected", "concept_ai", "concept_correct",
                    "osi_expected", "osi_ai", "osi_correct", "severity", "confidence",
                    "human_decision", "root_cause_credit", "answer_key_overlap",
                    "answer_key_missed_terms", "evidence_quoted",
                    "evidence_passes", "identifier_verdict"])
        for r in rows:
            w.writerow([r["case_id"], r["concept_tag_expected"], r["concept_tag_ai"],
                        r["concept_correct"], r["osi_layer_expected"], r["osi_layer_ai"],
                        r["osi_correct"], r["severity"], r["confidence"],
                        r["human_decision"], r["root_cause_credit"],
                        r["answer_key_overlap"], "; ".join(r["answer_key_missed_terms"]),
                        r["evidence_quoted"], r["evidence_passes"],
                        r["identifier_verdict"]])

    # ---- report ----
    if is_seeded:
        print("NOTE: results.csv is the seeded set (seed_results.py), so these figures")
        print("      describe authored data, not measured model behaviour. Run")
        print("      diagnose.py against a live provider before reporting them.\n")
    else:
        print("Provenance: live model run -- these are measured results.\n")

    print(f"Scored {total} cases ({len(reviewed)} human-reviewed)\n")
    print(f"  concept_tag accuracy   {overall['concept_accuracy']:.1%}")
    print(f"  OSI layer accuracy     {overall['osi_accuracy']:.1%}")
    print(f"  root-cause score       {overall['root_cause_score']:.1%}  (Accepted=1, Edited=0.5, Rejected=0)")
    print(f"  accepted outright      {overall['accepted_rate']:.1%}")
    print(f"  evidence quoted        {overall['evidence_quote_rate']:.1%}")
    print(f"  evidence passes        {overall['evidence_pass_rate']:.1%}")
    print(f"  answer-key overlap     {overall['answer_key_overlap']:.1%}  (mean, vs cases.csv expected_fault)\n")

    print(f"Answer-key comparison -- cases whose root_cause misses most of the")
    print(f"expected fault's key terms (overlap < {LOW_OVERLAP:.0%}):")
    for r in sorted(flagged, key=lambda r: r["answer_key_overlap"]):
        mark = "<- corrected by reviewer" if r["case_id"] in corrected_ids else "<- ACCEPTED by reviewer"
        print(f"  {r['case_id']}  overlap {r['answer_key_overlap']:.0%}  {r['human_decision']:<9} {mark}")
    print(f"  precision {agreement['precision']:.0%} "
          f"({len(flagged_ids & corrected_ids)}/{len(flagged_ids)} flagged cases were corrected), "
          f"recall {agreement['recall']:.0%} "
          f"({len(flagged_ids & corrected_ids)}/{len(corrected_ids)} corrections were flagged)")
    if agreement["corrected_but_not_flagged"]:
        print(f"  missed by the lexical check: {', '.join(agreement['corrected_but_not_flagged'])}")
    print()

    print("Calibration -- accuracy within each self-reported confidence bucket")
    print(f"{'confidence':<12}{'n':>4}{'accepted':>10}{'root-cause':>12}{'osi':>8}{'evidence':>10}")
    for c in CONFIDENCE_ORDER:
        b = by_confidence[c]
        if not b["n"]:
            continue
        print(f"{c:<12}{b['n']:>4}{b['accepted_rate']:>9.0%}{b['root_cause_score']:>12.0%}"
              f"{b['osi_accuracy']:>8.0%}{b['evidence_pass_rate']:>10.0%}")

    print("\nBy severity")
    print(f"{'severity':<12}{'n':>4}{'accepted':>10}{'root-cause':>12}")
    for s in SEVERITY_ORDER:
        b = by_severity[s]
        if not b["n"]:
            continue
        print(f"{s:<12}{b['n']:>4}{b['accepted_rate']:>9.0%}{b['root_cause_score']:>12.0%}")

    print("\nBy fault category")
    print(f"{'category':<12}{'n':>4}{'accepted':>10}{'osi':>8}{'evidence':>10}")
    for c in CONCEPT_ORDER:
        b = by_concept[c]
        if not b["n"]:
            continue
        print(f"{c:<12}{b['n']:>4}{b['accepted_rate']:>9.0%}{b['osi_accuracy']:>8.0%}"
              f"{b['evidence_pass_rate']:>10.0%}")

    if summary["osi_confusion"]:
        print("\nOSI layer misclassifications (expected -> predicted)")
        for m in summary["osi_confusion"]:
            print(f"  {m['expected']:<12} -> {m['predicted']:<12} x{m['count']}")

    print(f"\nWrote {out_json}\nWrote {out_csv}")


if __name__ == "__main__":
    main()
