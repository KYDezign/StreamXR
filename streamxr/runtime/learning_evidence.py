"""Weigh comparable observations collected by the runtime, separately from model output."""
import json
from collections.abc import Mapping


def _value_key(value):
    # JSON distinguishes false from zero and rejects NaN/infinity.
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def evaluate_claim(expected, observations, *, scope):
    """Scope identifies the subject, revision and check. Producers supply trusted adapter output only.

    kind=readback is a direct tool observation. kind=source is an exact located excerpt:
    it establishes attribution only. A model suggestion, tool timeout or missing field is inconclusive.
    """
    if not isinstance(scope, str) or not scope.strip() or expected is None:
        raise ValueError("A scoped, testable expectation is required")
    target = _value_key(expected)
    comparable = {}
    sources = set()
    older = set()
    for row in observations:
        if not isinstance(row, Mapping):
            continue
        ref = row.get("ref")
        if not isinstance(ref, str) or not ref.strip() or row.get("scope") != scope:
            continue
        if row.get("stale") is True:
            older.add(ref)
        elif row.get("kind") == "source" and row.get("excerptMatched") is True:
            sources.add(ref)
        elif row.get("kind") == "readback" and row.get("available") is True and row.get("value") is not None:
            comparable.setdefault(_value_key(row["value"]), set()).add(ref)

    if comparable:
        refs = sorted(set().union(*comparable.values()))
        if len(comparable) > 1:
            status = "conflicting"
        else:
            status = "verified" if target in comparable else "contradicted"
    elif sources:
        status, refs = "source_only", sorted(sources)
    elif older:
        status, refs = "outdated", sorted(older)
    else:
        status, refs = "unverified", []
    return {"status": status, "scope": scope, "evidenceRefs": refs}
