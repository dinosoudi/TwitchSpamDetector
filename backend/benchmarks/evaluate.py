"""Select on validation only, then score the held-out set once per rule."""

import argparse
import json
from pathlib import Path

from app.modules.detection.ml.models import (
    INVITATIONS,
    MODELS,
    PROMOTION,
    load_classifier,
    score_batch,
)
from benchmarks.corpus import REGRESSION, TEST, VALIDATION

GRID = (0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95)
HIGH = 0.90


def flatten(groups):
    return [row for rows in groups.values() for row in rows]


def check_splits():
    validation, test = flatten(VALIDATION), flatten(TEST)
    texts = [row[2].casefold().strip() for row in validation + test]
    if (
        VALIDATION.keys() & TEST.keys()
        or len(set(texts)) != len(texts)
        or set(texts) & {row[2].casefold().strip() for row in REGRESSION}
    ):
        raise ValueError("Overlapping examples or families")
    if any(value not in (0, 1) for row in validation + test for value in row[:2]):
        raise ValueError("Ambiguous labels must be held separately")


def metrics(rows, index, scores, threshold, details=False):
    tp = fp = tn = fn = 0
    errors = []
    for row, score in zip(rows, scores, strict=True):
        actual = bool(row[index])
        predicted = score >= threshold
        if actual and predicted:
            tp += 1
        elif predicted:
            fp += 1
        elif actual:
            fn += 1
        else:
            tn += 1
        if details and predicted != actual:
            errors.append(
                {"type": "FP" if predicted else "FN", "text": row[2], "score": score}
            )
    n = len(rows)
    high = [
        row[index]
        for row, score in zip(rows, scores, strict=True)
        if score >= max(HIGH, threshold)
    ]
    result = {
        "threshold": threshold,
        "n": n,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
        "coverage": len(scores) / n,
        "candidate_fraction": (tp + fp) / n,
        "high_n": len(high),
        "high_fraction": len(high) / n,
        "high_precision": sum(high) / len(high) if high else None,
    }
    if details:
        result["errors"] = errors
    return result


def select(classifier, model, index):
    rows = flatten(VALIDATION)
    trials = []
    for variant in INVITATIONS if model == PROMOTION else ["original"]:
        scores = score_batch(classifier, model, [row[2] for row in rows], variant)
        for threshold in GRID:
            trials.append(
                {"variant": variant, **metrics(rows, index, scores, threshold)}
            )
    # Stable ties prefer original and then the lowest threshold.
    selected = max(
        trials, key=lambda trial: (trial["f1"] or 0, trial["precision"] or 0)
    )
    return {
        "validation": trials,
        "variant": selected["variant"],
        "threshold": selected["threshold"],
    }


def evaluate(device):
    import torch
    import transformers

    check_splits()
    classifiers = [load_classifier(model, device) for model in MODELS]
    report = {
        "device": str(classifiers[0].device),
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "high_cutoff": HIGH,
        "selection": "max F1, precision, original, lowest threshold",
        "rules": {},
    }
    for i, model in enumerate(MODELS):
        report["rules"][model.name] = {
            "revision": model.revision,
            **select(classifiers[i], model, i),
        }

    test = flatten(TEST)
    regression = [
        {"text": t, "context": c, "toxicity": a, "promotion": b}
        for a, b, t, c in REGRESSION
    ]
    for i, model in enumerate(MODELS):
        rule = report["rules"][model.name]
        scores = score_batch(
            classifiers[i], model, [r[2] for r in test], rule["variant"]
        )
        rule["test"] = metrics(test, i, scores, rule["threshold"], details=True)
        for variant in dict.fromkeys(["original", rule["variant"]]):
            scores = score_batch(
                classifiers[i], model, [r["text"] for r in regression], variant
            )
            for row, score in zip(regression, scores, strict=True):
                row[f"score_{model.rule_id}_{variant}"] = score
    report["regression"] = regression
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    results = evaluate(args.device)
    args.output.write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for name, rule in results["rules"].items():
        print(name, rule["variant"], json.dumps(rule["test"]))
