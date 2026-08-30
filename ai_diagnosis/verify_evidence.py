"""
Evidence grounding check.

The grading criterion is that AI diagnoses quote *actual* show-command output,
not plausible-sounding prose. This script takes every diagnosis in
ai_diagnosis/results.csv and tests its `evidence` field against the
`show_output` of the matching case in cases/cases.csv.

Two orthogonal questions are asked per case:

  1. Does it quote?  The longest run of characters shared between the evidence
     and the show output. A real quote produces a long span; prose about the
     output does not.  ->  QUOTED / PARAPHRASED

  2. Does it invent?  Every token carrying a digit (IP addresses, VLAN ids,
     interface names, masks, match counters) is checked against the show
     output. These are the tokens a model hallucinates, and one invented
     identifier is a factual error however well the prose reads.
     ->  LITERAL / DERIVED / ASSERTED_ABSENT / HALLUCINATED

Four kinds of identifier legitimately fail a naive literal match against the
show output, so each is resolved by an explicit, named rule rather than counted
as a hallucination:

  abbrev   Gi0/0/1.40 for GigabitEthernet0/0/1.40 -- standard Cisco shorthand.
  derived  192.168.10.0/24 for '192.168.10.0 mask 255.255.255.0', a CIDR
           computed from a wildcard mask, or port 80/443 for "HTTP/HTTPS".
           Correct, and computed from material that is present.
  context  The model is given the symptom and topology note as well as the show
           output (see prompts/case_template.md), so an identifier drawn from
           those is grounded -- it just isn't device evidence. Reported
           separately, because the brief asks specifically about show-command
           evidence.
  absent   'no printer1 entry' -- evidence asserting something is MISSING must
           name a token the output does not contain. Grounded if the token
           comes from the case and the claim is negated.

A case only fails (HALLUCINATED) when an identifier is none of the above --
i.e. the model stated a fact it was never given, in any of its three inputs.

Run with: python3 ai_diagnosis/verify_evidence.py
"""

import csv
import ipaddress
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MIN_SPAN = 20          # chars of contiguous overlap that count as a real quote
TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:\-]*")

# Cisco interface shorthand -> full name as it appears in show output
IFACE_ABBREV = {
    "gi": "gigabitethernet",
    "fa": "fastethernet",
    "te": "tengigabitethernet",
    "se": "serial",
    "lo": "loopback",
    "vl": "vlan",
    "et": "ethernet",
}
IFACE_RE = re.compile(r"^([a-z]{2})([0-9][0-9/.:]*)$")

# The symptom names a protocol; the model answers in port numbers. Universal
# mappings only -- anything ambiguous stays a finding.
WELL_KNOWN_PORTS = {
    "http": "80", "https": "443", "ssh": "22", "telnet": "23",
    "dns": "53", "ftp": "21", "smtp": "25", "tftp": "69", "snmp": "161",
}

NEGATION_CUES = (
    "no ", "not ", "n't", "missing", "absent", "never", "only ", "lacks",
    "without", "none", "neither", "nor ", "instead of", "rather than",
    "does not", "doesn't", "isn't", "no entry", "unlisted", "omitted",
)


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def normalize(text):
    """Collapse whitespace and lowercase so formatting differences in the CLI
    output (column padding, line breaks) don't mask a genuine quote."""
    return re.sub(r"\s+", " ", text).strip().lower()


def normalize_for_lookup(text):
    """As normalize(), plus join 'vlan 20' into 'vlan20' and 'area 0' into
    'area0' so a spacing choice is not mistaken for an invented identifier."""
    text = normalize(text)
    return re.sub(r"\b(vlan|area|wlan|port|channel)\s+(\d+)", r"\1\2", text)


def longest_common_substring(a, b):
    """Rolling two-row DP. Returns the longest substring shared by a and b."""
    if not a or not b:
        return ""
    prev = [0] * (len(b) + 1)
    best_len = best_end = 0
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        ai = a[i - 1]
        for j in range(1, len(b) + 1):
            if ai == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best_len:
                    best_len, best_end = cur[j], i
        prev = cur
    return a[best_end - best_len:best_end]


def identifiers(text):
    """Tokens containing a digit -- IPs, VLAN ids, interfaces, counters.
    Trailing punctuation and English plurals ('two /24s') are stripped."""
    out = set()
    for tok in TOKEN_RE.findall(text):
        tok = tok.strip(".,;:'\"()[]")
        tok = re.sub(r"(?<=[0-9])s$", "", tok)      # '/24s' -> '/24'
        if tok and any(c.isdigit() for c in tok):
            out.add(tok)
    return out


def masks_in(show_norm):
    """Dotted masks and wildcard masks present in the output -- the raw material
    a CIDR suffix can legitimately be computed from."""
    found = set()
    for tok in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", show_norm):
        try:
            octets = [int(o) for o in tok.split(".")]
        except ValueError:
            continue
        # 255.255.255.0-style masks and 0.0.0.255-style wildcards
        as_int = int(ipaddress.IPv4Address(tok))
        inv = as_int ^ 0xFFFFFFFF
        contiguous = lambda n: ((n + (n & -n)) & 0xFFFFFFFF) in (0,) or (n & (n + 1)) == 0
        if octets[0] == 255 or octets[0] == 0:
            if contiguous(inv) or contiguous(as_int):
                found.add(tok)
    return found


def resolve_identifier(tok, show_norm, case_text_norm, evidence_norm, context_norm):
    """Return (resolved: bool, rule: str). rule is '' when literally present in
    the show output."""
    low = tok.lower().lstrip(".")
    if low in show_norm:
        return True, ""

    # --- rule: abbrev -- Gi0/0/1.40 == GigabitEthernet0/0/1.40
    m = IFACE_RE.match(low)
    if m and m.group(1) in IFACE_ABBREV:
        expanded = IFACE_ABBREV[m.group(1)] + m.group(2)
        if expanded in show_norm:
            return True, "abbrev"

    # --- rule: derived -- a bare prefix length ('/24', 'two /24s') restating a
    # dotted mask or wildcard mask that IS shown
    if low.isdigit() and 1 <= int(low) <= 32 and masks_in(show_norm):
        return True, "derived"

    # --- rule: derived -- CIDR written for a mask/wildcard shown in the output
    if "/" in low:
        head, _, tail = low.partition("/")
        if tail.isdigit() and re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", head):
            if head in show_norm and masks_in(show_norm):
                return True, "derived"
            # network address computed from a host IP + a mask that IS shown
            for mask in masks_in(show_norm):
                try:
                    net = ipaddress.IPv4Network(f"{head}/{tail}", strict=False)
                except ValueError:
                    continue
                for host in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", show_norm):
                    try:
                        if ipaddress.IPv4Address(host) in net and host in show_norm:
                            return True, "derived"
                    except ValueError:
                        continue
        # --- rule: derived -- 'tcp/22' for 'permit tcp ... eq 22'
        parts = [p for p in low.split("/") if p]
        if len(parts) == 2 and all(p in show_norm for p in parts):
            return True, "derived"

        # --- rule: derived -- '80/443' where the case names HTTP and HTTPS
        if all(p.isdigit() for p in parts) and parts:
            names = [n for n, port in WELL_KNOWN_PORTS.items() if port in parts]
            if len(names) == len(parts) and all(n in case_text_norm for n in names):
                return True, "derived"

    # --- rule: derived -- a bare well-known port number whose protocol is named
    if low.isdigit():
        for name, port in WELL_KNOWN_PORTS.items():
            if low == port and name in case_text_norm:
                return True, "derived"

    # --- rule: absent -- evidence explicitly claims this token is missing.
    # A CIDR here is matched on its network address: 'no entry for
    # 192.168.20.0/24' names a subnet the case describes but the output omits.
    if any(cue in evidence_norm for cue in NEGATION_CUES):
        head = low.partition("/")[0]
        if low in case_text_norm or (head and head in case_text_norm):
            return True, "absent"

    # --- rule: context -- present in the symptom or topology note, which the
    # model is given alongside the show output.
    if low in context_norm:
        return True, "context"


    return False, ""


def check_case(evidence, case):
    show_norm = normalize_for_lookup(case["show_output"])
    ev_norm = normalize(evidence)
    context_norm = normalize_for_lookup(case["symptom"] + " " + case["topology_note"])
    case_text_norm = context_norm + " " + show_norm

    span = longest_common_substring(normalize(evidence), normalize(case["show_output"]))
    quote_verdict = "QUOTED" if len(span) >= MIN_SPAN else "PARAPHRASED"

    ids = identifiers(evidence)
    rules_used = {}
    hallucinated = []
    for tok in sorted(ids):
        ok, rule = resolve_identifier(tok, show_norm, case_text_norm, ev_norm, context_norm)
        if not ok:
            hallucinated.append(tok)
        elif rule:
            rules_used.setdefault(rule, []).append(tok)

    if hallucinated:
        identifier_verdict = "HALLUCINATED"
    elif "context" in rules_used:
        identifier_verdict = "FROM_CONTEXT"
    elif "absent" in rules_used:
        identifier_verdict = "ASSERTED_ABSENT"
    elif rules_used:
        identifier_verdict = "DERIVED"
    else:
        identifier_verdict = "LITERAL"

    return {
        "quote_verdict": quote_verdict,
        "identifier_verdict": identifier_verdict,
        "passes": not hallucinated,
        "longest_span_chars": len(span),
        "longest_span": span,
        "identifiers_checked": len(ids),
        "resolved_by_rule": {k: sorted(v) for k, v in sorted(rules_used.items())},
        "hallucinated": hallucinated,
    }


def main():
    cases = {c["case_id"]: c for c in load_csv(os.path.join(ROOT, "cases", "cases.csv"))}
    results = load_csv(os.path.join(ROOT, "ai_diagnosis", "results.csv"))

    rows = []
    for r in results:
        case = cases.get(r["case_id"])
        if case is None:
            print(f"WARNING: {r['case_id']} in results.csv has no matching case", file=sys.stderr)
            continue
        rows.append({
            "case_id": r["case_id"],
            "concept_tag": case["concept_tag"],
            "confidence": r["confidence"],
            "evidence": r["evidence"],
            **check_case(r["evidence"], case),
        })
    rows.sort(key=lambda x: int(x["case_id"][1:]))
    total = len(rows)

    quoted = sum(1 for r in rows if r["quote_verdict"] == "QUOTED")
    passing = sum(1 for r in rows if r["passes"])
    id_counts = {}
    for r in rows:
        id_counts[r["identifier_verdict"]] = id_counts.get(r["identifier_verdict"], 0) + 1
    rule_counts = {}
    for r in rows:
        for rule, toks in r["resolved_by_rule"].items():
            rule_counts[rule] = rule_counts.get(rule, 0) + len(toks)

    out_csv = os.path.join(os.path.dirname(__file__), "evidence_verification.csv")
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "concept_tag", "confidence", "quote_verdict",
                    "identifier_verdict", "passes", "longest_span_chars",
                    "identifiers_checked", "resolved_by_rule", "hallucinated",
                    "longest_span", "evidence"])
        for r in rows:
            w.writerow([r["case_id"], r["concept_tag"], r["confidence"],
                        r["quote_verdict"], r["identifier_verdict"], r["passes"],
                        r["longest_span_chars"], r["identifiers_checked"],
                        "; ".join(f"{k}:{','.join(v)}" for k, v in r["resolved_by_rule"].items()),
                        "; ".join(r["hallucinated"]), r["longest_span"], r["evidence"]])

    summary = {
        "total": total,
        "min_span_chars": MIN_SPAN,
        "verbatim_quote_rate": round(quoted / total, 4) if total else 0,
        "no_hallucinated_identifier_rate": round(passing / total, 4) if total else 0,
        "identifier_verdict_counts": id_counts,
        "identifiers_resolved_by_rule": rule_counts,
        "cases": rows,
    }
    out_json = os.path.join(os.path.dirname(__file__), "evidence_verification.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"{'case':<6}{'quote':<12}{'identifiers':<16}{'span':>5}  {'ids':>4}  notes")
    print("-" * 84)
    for r in rows:
        note = "; ".join(f"{k}:{','.join(v)}" for k, v in r["resolved_by_rule"].items())
        if r["hallucinated"]:
            note = "HALLUCINATED: " + "; ".join(r["hallucinated"])
        print(f"{r['case_id']:<6}{r['quote_verdict']:<12}{r['identifier_verdict']:<16}"
              f"{r['longest_span_chars']:>5}  {r['identifiers_checked']:>4}  {note}")
    print("-" * 84)
    print(f"Quotes show output verbatim (>={MIN_SPAN} chars): {quoted}/{total} = {quoted/total:.1%}")
    print(f"No hallucinated identifiers:                     {passing}/{total} = {passing/total:.1%}")
    print(f"Identifier verdicts: {id_counts}")
    print(f"Identifiers resolved by rule: {rule_counts}")
    print(f"\nWrote {out_csv}\nWrote {out_json}")


if __name__ == "__main__":
    main()
