"""
Tests for the evidence grounding checker.

The checker's job is to fail on invented evidence without failing on the three
things a competent engineer legitimately writes: Cisco interface shorthand, a
CIDR computed from a mask that IS shown, and a claim that something is missing.
Each case below pins one of those behaviours.

Run with: python3 ai_diagnosis/test_verify_evidence.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from verify_evidence import check_case

SHOW_IFACE = """R1# show ip interface brief
Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0/1.10 192.168.10.1   YES manual up                    up
GigabitEthernet0/0/1.40 192.168.40.1   YES manual administratively down down"""

SHOW_POOL = """R1# show ip dhcp pool SALES
Pool SALES :
 Network         : 192.168.10.0    mask 255.255.255.0
 Leased addresses : 254"""

SHOW_DNS = """DNS1# show host-records netsage.local
server1     A   192.168.30.20
switch1     A   192.168.30.2"""

SHOW_SERIAL = """R1# show ip interface brief | include Serial
Serial0/1/0  10.0.0.1   YES manual up   up"""


def case(show_output, symptom="", topology_note=""):
    return {"show_output": show_output, "symptom": symptom, "topology_note": topology_note}


TESTS = [
    # (name, evidence, case, expected quote_verdict, expected identifier_verdict)
    ("literal quote",
     "'show ip interface brief' shows GigabitEthernet0/0/1.40 administratively down",
     case(SHOW_IFACE), "QUOTED", "LITERAL"),

    ("interface shorthand is not a hallucination",
     "'show ip interface brief' shows Gi0/0/1.40 status 'administratively down', protocol 'down'.",
     case(SHOW_IFACE), "QUOTED", "DERIVED"),

    ("CIDR computed from a mask that is shown",
     "'show ip dhcp pool SALES' shows 'Leased addresses : 254' on a 192.168.10.0/24 pool.",
     case(SHOW_POOL), "QUOTED", "DERIVED"),

    ("claiming a record is absent is grounded when the case names it",
     "'show host-records netsage.local' lists only server1 and switch1, no printer1 entry.",
     case(SHOW_DNS, symptom="PC cannot resolve printer1.netsage.local"),
     "QUOTED", "ASSERTED_ABSENT"),

    ("subnet asserted with no mask anywhere in the output is flagged",
     "R1 Se0/1/0 = 10.0.0.1 (10.0.0.0/30) -- wrong subnet.",
     case(SHOW_SERIAL), "PARAPHRASED", "HALLUCINATED"),

    ("wholly invented output is flagged",
     "'show access-lists' shows ACL 199 denying 172.16.99.0 with 4213 matches.",
     case(SHOW_IFACE), "PARAPHRASED", "HALLUCINATED"),

    ("prose with no invented identifiers passes but does not count as a quote",
     "The gateway subinterface for the affected VLAN is down.",
     case(SHOW_IFACE), "PARAPHRASED", "LITERAL"),
]


def main():
    failures = 0
    for name, evidence, c, want_quote, want_ident in TESTS:
        got = check_case(evidence, c)
        ok = got["quote_verdict"] == want_quote and got["identifier_verdict"] == want_ident
        if not ok:
            failures += 1
        print(f"{'PASS' if ok else 'FAIL'}: {name}")
        if not ok:
            print(f"      want quote={want_quote} identifiers={want_ident}")
            print(f"      got  quote={got['quote_verdict']} identifiers={got['identifier_verdict']}"
                  f" hallucinated={got['hallucinated']} rules={got['resolved_by_rule']}")

    print()
    if failures:
        print(f"{failures} of {len(TESTS)} tests failed.")
        sys.exit(1)
    print(f"All {len(TESTS)} evidence-checker tests passed.")


if __name__ == "__main__":
    main()
