"""Pure deterministic LLM-judge calibration metrics and confusion matrix."""

from typing import Any

LABELS = ("PASS", "FAIL", "REVIEW_REQUIRED")


def compute_calibration_metrics(
    pairs: list[dict[str, str]],
) -> tuple[dict[str, Any], dict[str, dict[str, int]]]:
    """Compare judge verdicts against independent reference labels.

    Positive class for binary precision/recall/F1 is FAIL (defect detection).
    Returns (metrics_dict, confusion_matrix) where denominators are explicit and
    zero-denominator metrics return None.
    """
    matrix: dict[str, dict[str, int]] = {ref: {pred: 0 for pred in LABELS} for ref in LABELS}
    total = len(pairs)
    exact_agree = 0
    decided_pairs = 0
    decided_agree = 0
    abstentions = 0
    false_passes = 0  # reference FAIL, judge PASS (critical error!)
    false_fails = 0  # reference PASS, judge FAIL
    tp_fail = 0  # reference FAIL, judge FAIL
    fp_fail = 0  # reference != FAIL, judge FAIL
    fn_fail = 0  # reference FAIL, judge != FAIL
    ref_fail_count = 0
    ref_pass_count = 0

    for p in pairs:
        ref = p["reference"]
        pred = p["predicted"]
        if ref in matrix and pred in matrix[ref]:
            matrix[ref][pred] += 1
        if ref == pred:
            exact_agree += 1
        if pred == "REVIEW_REQUIRED":
            abstentions += 1
        elif ref in {"PASS", "FAIL"}:
            decided_pairs += 1
            if ref == pred:
                decided_agree += 1
        if ref == "FAIL":
            ref_fail_count += 1
            if pred == "PASS":
                false_passes += 1
            if pred == "FAIL":
                tp_fail += 1
            else:
                fn_fail += 1
        elif ref == "PASS":
            ref_pass_count += 1
            if pred == "FAIL":
                false_fails += 1
        if pred == "FAIL" and ref != "FAIL":
            fp_fail += 1

    precision = tp_fail / (tp_fail + fp_fail) if (tp_fail + fp_fail) > 0 else None
    recall = tp_fail / (tp_fail + fn_fail) if (tp_fail + fn_fail) > 0 else None
    f1 = (
        (2 * precision * recall) / (precision + recall)
        if precision is not None and recall is not None and (precision + recall) > 0
        else None
    )

    # Cohen's kappa across all 3 classes
    if total > 0:
        p_o = exact_agree / total
        p_e = sum(
            (sum(matrix[lbl].values()) / total) * (sum(matrix[r][lbl] for r in LABELS) / total)
            for lbl in LABELS
        )
        kappa = (p_o - p_e) / (1.0 - p_e) if (1.0 - p_e) > 0 else None
    else:
        kappa = None

    metrics = {
        "total_examples": total,
        "raw_agreement_rate": round(exact_agree / total, 4) if total > 0 else None,
        "decided_case_coverage": round(decided_pairs / total, 4) if total > 0 else None,
        "decided_agreement_rate": (
            round(decided_agree / decided_pairs, 4) if decided_pairs > 0 else None
        ),
        "abstention_rate": round(abstentions / total, 4) if total > 0 else None,
        "false_pass_rate": round(false_passes / ref_fail_count, 4) if ref_fail_count > 0 else None,
        "false_fail_rate": round(false_fails / ref_pass_count, 4) if ref_pass_count > 0 else None,
        "critical_false_passes": false_passes,
        "precision_fail_class": round(precision, 4) if precision is not None else None,
        "recall_fail_class": round(recall, 4) if recall is not None else None,
        "f1_fail_class": round(f1, 4) if f1 is not None else None,
        "cohens_kappa": round(kappa, 4) if kappa is not None else None,
    }
    return metrics, matrix
