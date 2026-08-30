"""
Sanity tests proving each rule fires on its target sample lab and nothing
fires on the clean lab (no false positives). Run with: python3 test_checkers.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from sample_data import ALL_SAMPLES
from checkers import run_all_checks

EXPECTED_CHECKS = {
    "duplicate_ip (ref: C08)": {"duplicate_ip"},
    "mask_mismatch (ref: C18)": {"mask_mismatch"},
    "gateway_mismatch (ref: C05)": {"gateway_mismatch"},
    "interface_down (ref: C07)": {"interface_down"},
    "missing_vlan (ref: C02)": {"missing_vlan", "interface_down"},
    "missing_route (ref: C17)": {"missing_route"},
    "invalid_next_hop (ref: C20, before fix)": {"invalid_next_hop"},
    "invalid_next_hop (ref: C20, after fix)": set(),
    "clean_lab (no injected faults)": set(),
}


def main():
    all_ok = True
    for state in ALL_SAMPLES:
        findings = run_all_checks(state)
        got = {f.check for f in findings}
        expected = EXPECTED_CHECKS[state.label]
        ok = got == expected
        all_ok &= ok
        print(f"{'PASS' if ok else 'FAIL'}: {state.label} -> got={got} expected={expected}")
    if not all_ok:
        sys.exit(1)
    print("\nAll rule-checker tests passed.")


if __name__ == "__main__":
    main()
