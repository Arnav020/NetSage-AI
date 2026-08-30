"""
CLI entry point for the rule checker. Runs the six deterministic checks
against the curated sample lab states (one per fault category, plus a
clean lab) and prints a report. Also writes the same report to
sample_output.txt so it can be attached as a deliverable.

Usage:
    python3 run_checks.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from sample_data import ALL_SAMPLES
from checkers import run_all_checks


def format_report() -> str:
    lines = []
    lines.append("=" * 70)
    lines.append("NetSage AI -- Rule Checker Report")
    lines.append("=" * 70)

    total_findings = 0
    for state in ALL_SAMPLES:
        findings = run_all_checks(state)
        total_findings += len(findings)
        lines.append("")
        lines.append(f"Lab: {state.label}")
        lines.append("-" * 70)
        if not findings:
            lines.append("  No issues found.")
        for f in findings:
            lines.append(f"  [{f.severity:6}] ({f.check}) {f.device}: {f.message}")

    lines.append("")
    lines.append("=" * 70)
    lines.append(f"Total findings across {len(ALL_SAMPLES)} sample labs: {total_findings}")
    lines.append("=" * 70)
    return "\n".join(lines)


def main():
    report = format_report()
    print(report)
    out_path = os.path.join(os.path.dirname(__file__), "sample_output.txt")
    with open(out_path, "w") as f:
        f.write(report + "\n")


if __name__ == "__main__":
    main()
