"""
Builds review/responsible_ai_log.md from the reviewer's own entries in
review/review_log.csv.

This is a formatting step, not an authoring one: every judgement and every
explanation is copied verbatim from what the reviewer wrote. It exists so the
log cannot drift out of sync with the review it is supposed to document -- the
failure mode that made the previous hand-written log describe diagnoses the
model never produced.

Run with: python3 review/make_responsible_ai_log.py
"""

import csv
import json
import os
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    review = load_csv(os.path.join(ROOT, "review", "review_log.csv"))
    cases = {c["case_id"]: c for c in load_csv(os.path.join(ROOT, "cases", "cases.csv"))}
    results = {r["case_id"]: r for r in load_csv(os.path.join(ROOT, "ai_diagnosis", "results.csv"))}

    ev_path = os.path.join(ROOT, "ai_diagnosis", "evidence_verification.json")
    ev = {}
    if os.path.exists(ev_path):
        with open(ev_path, encoding="utf-8") as f:
            ev = {c["case_id"]: c for c in json.load(f)["cases"]}

    corrected = [r for r in review if r["human_decision"].strip() in ("Edited", "Rejected")]
    corrected.sort(key=lambda r: int(r["case_id"][1:]))
    counts = {d: sum(1 for r in review if r["human_decision"].strip() == d)
              for d in ("Accepted", "Edited", "Rejected")}
    reviewers = sorted({r["reviewer"].strip() for r in review if r["reviewer"].strip()})

    out = [
        "# Responsible AI Log",
        "",
        f"_Generated from `review/review_log.csv` on {date.today().isoformat()}._",
        "",
        "NetSage AI is a decision-support tool, not an autonomous fixer. Every",
        "diagnosis it produces is reviewed by a human before any change is applied to",
        "a device. This log records the cases where that review changed the outcome.",
        "",
        "## Summary",
        "",
        f"- **Cases reviewed:** {len(review)}",
        f"- **Accepted as-is:** {counts['Accepted']}",
        f"- **Edited:** {counts['Edited']}",
        f"- **Rejected:** {counts['Rejected']}",
        f"- **Corrected by a human ({counts['Edited'] + counts['Rejected']} total"
        f" — the brief requires at least 5):** "
        + ", ".join(r["case_id"] for r in corrected),
        f"- **Reviewer(s):** {', '.join(reviewers)}",
        "",
        "Decision meanings: **Accepted** — the root cause matched the expected fault and",
        "the cited evidence supported it. **Edited** — partially right, or right for the",
        "wrong reason; the reviewer rewrote the root cause. **Rejected** — not supported",
        "by the evidence shown; discarded and re-diagnosed.",
        "",
        "---",
        "",
        "## Corrected cases",
        "",
    ]

    for r in corrected:
        cid = r["case_id"]
        case, res = cases.get(cid, {}), results.get(cid, {})
        verdict = ev.get(cid, {}).get("identifier_verdict", "")
        out += [
            f"### {cid} — {r['concept_tag']} ({r['severity']} severity) — **{r['human_decision']}**",
            "",
            f"**Symptom.** {case.get('symptom', '')}",
            "",
            f"**What the AI said** (confidence: _{res.get('confidence', '')}_):",
            "",
            f"> {res.get('root_cause', '')}",
            "",
            "**Evidence it cited:**",
            "",
            f"> {res.get('evidence', '')}",
            "",
        ]
        if verdict == "HALLUCINATED":
            tokens = ", ".join(f"`{t}`" for t in ev.get(cid, {}).get("hallucinated", []))
            out += [
                f"**Automated evidence check:** FAILED — cited {tokens}, which does not",
                "appear in the symptom, topology note, or show output the model was given.",
                "",
            ]
        out += [
            "**Reviewer's corrected root cause:**",
            "",
            f"> {r['corrected_root_cause']}",
            "",
            "**Why the AI was wrong.**",
            "",
            r["reviewer_notes"],
            "",
            f"_Reviewed by {r['reviewer']}._",
            "",
            "---",
            "",
        ]

    out += [
        "## What this shows",
        "",
        "The corrections above are not all the same kind of failure, and that",
        "distinction is the point of keeping this log:",
        "",
        "- Some diagnoses were **plausible but unsupported** — the reasoning was sound",
        "  in general terms, but the specific evidence did not back it.",
        "- Some were **right in outline and wrong in mechanism** — the correct subsystem",
        "  identified, the actual cause missed.",
        "- At least one cited a value the model was **never given**, which reads as",
        "  authoritative and is the hardest kind for a busy engineer to catch.",
        "",
        "This is why the human review step is mandatory rather than advisory. An",
        "unreviewed diagnosis that is confident, well-written, and wrong is more",
        "dangerous than one that is obviously uncertain.",
        "",
    ]

    path = os.path.join(ROOT, "review", "responsible_ai_log.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"Wrote {path}")
    print(f"  {len(corrected)} corrected cases documented: "
          f"{', '.join(r['case_id'] for r in corrected)}")
    print(f"  decisions: {counts}")
    if counts["Edited"] + counts["Rejected"] < 5:
        print("  WARNING: fewer than the 5 corrections the brief requires.")


if __name__ == "__main__":
    main()
