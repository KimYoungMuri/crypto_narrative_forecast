"""Constraint pass rates, in the sense of a checklist rather than one headline score."""

from __future__ import annotations


CHECKS = ("liquidity_ok", "timestamp_ok", "schema_ok", "citation_ok")


def constraint_pass_rates(records: list[dict]) -> dict[str, float]:
    if not records:
        return {"micro": 0.0, "macro": 0.0, "n": 0}
    passed = 0
    all_passed = 0
    for record in records:
        flags = [bool(record[name]) for name in CHECKS]
        passed += sum(flags)
        all_passed += int(all(flags))
    total = len(records) * len(CHECKS)
    return {"micro": passed / total, "macro": all_passed / len(records), "n": len(records)}
