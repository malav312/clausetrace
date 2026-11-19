"""Deterministic scorers. Each returns plain numbers/labels with no contract text.

Not scored here (needs an LLM judge calibrated against human labels): answer correctness
against `expected_answer`, `must_not_claim` violations, and semantic support of citations.
"""
import random

SCORER_VERSION = "deterministic-v2"  # v2: whitespace-tolerant quote matching
ABSTAIN = {"not_found", "needs_external_facts"}


def score_case(case: dict, parsed: dict | None, error: str | None) -> dict:
    gold = case["answerability"]
    row = {"case_id": case["id"], "family_id": case["family_id"], "category": case["category"],
           "gold_answerability": gold, "error": error}
    if parsed is None:
        return {**row, "pred_answerability": None, "answerability_exact": False, "outcome": "invalid_output",
                "citation_count": 0, "citation_integrity": None, "citation_exact_rate": None, "evidence_recall": 0.0 if case["evidence"] else None,
                "evidence_precision": None, "evidence_hit": False if case["evidence"] else None}
    pred = parsed["answerability"]
    return {**row, "pred_answerability": pred, "answerability_exact": pred == gold,
            "outcome": outcome(gold, pred), **citation_scores(parsed["citations"]),
            **evidence_scores(case["evidence"], parsed["citations"])}


def outcome(gold, pred):
    """Abstention view: does the model answer when it should, and hold back when it should?"""
    if gold in ABSTAIN:
        return "correct_abstain" if pred in ABSTAIN else "overclaim"
    return "false_abstain" if pred in ABSTAIN else "attempted"


def citation_scores(citations):
    if not citations:
        return {"citation_count": 0, "citation_integrity": None, "citation_exact_rate": None}
    # integrity: the quote is in the source, allowing whitespace-only differences;
    # exact_rate: the strict character-for-character view, kept so the two can be compared.
    return {"citation_count": len(citations),
            "citation_integrity": sum(c["valid"] for c in citations) / len(citations),
            "citation_exact_rate": sum(c.get("match") == "exact" for c in citations) / len(citations)}


def _merge(spans):
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def _length(spans):
    return sum(b - a for a, b in spans)


def _overlap(xs, ys):
    total, i, j = 0, 0, 0
    while i < len(xs) and j < len(ys):
        total += max(0, min(xs[i][1], ys[j][1]) - max(xs[i][0], ys[j][0]))
        if xs[i][1] < ys[j][1]:
            i += 1
        else:
            j += 1
    return total


def evidence_scores(gold_evidence, citations):
    """Character overlap between valid cited quotes and gold spans, per document.

    Recall: share of gold characters cited. Precision: share of cited characters inside gold.
    A quote that occurs several times is located at its first occurrence.
    """
    if not gold_evidence:
        return {"evidence_recall": None, "evidence_precision": None, "evidence_hit": None}
    docs = {e["document_id"] for e in gold_evidence} | {c["document_id"] for c in citations if c["valid"]}
    gold_len = pred_len = hit = 0
    for d in docs:
        g = _merge([(e["start"], e["end"]) for e in gold_evidence if e["document_id"] == d])
        p = _merge([(c["start"], c["end"]) for c in citations if c["valid"] and c["document_id"] == d])
        gold_len += _length(g)
        pred_len += _length(p)
        hit += _overlap(g, p)
    return {"evidence_recall": hit / gold_len if gold_len else None,
            "evidence_precision": hit / pred_len if pred_len else None,
            "evidence_hit": hit > 0}


def bootstrap_ci(values, iterations=2000, seed=0):
    """Percentile 95% CI of the mean. Small n gives wide intervals; that is the point."""
    values = [float(v) for v in values if v is not None]
    if not values:
        return {"mean": None, "low": None, "high": None, "n": 0}
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(iterations))
    return {"mean": round(sum(values) / len(values), 4), "low": round(means[int(.025 * iterations)], 4),
            "high": round(means[int(.975 * iterations) - 1], 4), "n": len(values)}


def summarize(rows):
    labels = ["answerable", "ambiguous", "not_found", "needs_external_facts", None]
    confusion = {g: {str(p): 0 for p in labels} for g in labels[:-1]}
    for r in rows:
        confusion[r["gold_answerability"]][str(r["pred_answerability"])] += 1
    outcomes = {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    by_category = {}
    for r in rows:
        by_category.setdefault(r["category"], []).append(r["answerability_exact"])
    return {
        "scorer_version": SCORER_VERSION,
        "cases": len(rows),
        "invalid_outputs": outcomes.get("invalid_output", 0),
        "metrics": {
            "answerability_accuracy": bootstrap_ci([r["answerability_exact"] for r in rows]),
            "evidence_hit_rate": bootstrap_ci([r["evidence_hit"] for r in rows]),
            "evidence_recall": bootstrap_ci([r["evidence_recall"] for r in rows]),
            "evidence_precision": bootstrap_ci([r["evidence_precision"] for r in rows]),
            "citation_integrity": bootstrap_ci([r["citation_integrity"] for r in rows]),
            "citation_exact_rate": bootstrap_ci([r["citation_exact_rate"] for r in rows]),
            "overclaim_rate": bootstrap_ci([r["outcome"] == "overclaim" for r in rows
                                            if r["gold_answerability"] in ABSTAIN]),
        },
        "outcomes": outcomes,
        "answerability_confusion": confusion,
        "answerability_accuracy_by_category": {k: round(sum(v) / len(v), 4) for k, v in sorted(by_category.items())},
    }
