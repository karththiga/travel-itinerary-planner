"""Train and evaluate an offline interest-to-attraction relevance model."""

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import re

DATASET = Path(__file__).with_name("attractions.csv")
INTERESTS = ("History", "Beach", "Nature", "Wildlife", "Culture", "Adventure",
             "Food", "Religious")


def tokenize(description):
    return re.findall(r"[a-z]+", description.lower())


def train(rows):
    vocabulary = sorted({word for row in rows for word in tokenize(row["description"])})
    classifiers = {}
    for interest in INTERESTS:
        positive = Counter()
        negative = Counter()
        for row in rows:
            counts = positive if interest in row["interests"].split("|") else negative
            counts.update(tokenize(row["description"]))
        positive_total = positive.total() + len(vocabulary)
        negative_total = negative.total() + len(vocabulary)
        # Equal class priors keep scores comparable across interests.
        classifiers[interest] = {
            word: math.log((positive[word] + 1) / positive_total)
            - math.log((negative[word] + 1) / negative_total)
            for word in vocabulary
        }

    return {"algorithm": "multinomial naive Bayes", "version": 1, "weights": classifiers}


def rank(model, interest, rows):
    weights = model["weights"][interest]
    return sorted(
        rows,
        key=lambda row: (
            -sum(weights.get(word, 0) for word in tokenize(row["description"])),
            row["name"],
        ),
    )


def evaluate(model, rows):
    results = {}
    for interest in INTERESTS:
        ranked = rank(model, interest, rows)
        relevant = sum(interest in row["interests"].split("|") for row in rows)
        hits = sum(interest in row["interests"].split("|") for row in ranked[:3])
        results[interest] = {
            "top_3": [row["name"] for row in ranked[:3]],
            "hit_at_1": interest in ranked[0]["interests"].split("|"),
            "precision_at_3": hits / 3,
            "recall_at_3": hits / relevant,
        }
    return {
        "mean_hit_at_1": sum(r["hit_at_1"] for r in results.values()) / len(results),
        "mean_precision_at_3": sum(r["precision_at_3"] for r in results.values()) / len(results),
        "mean_recall_at_3": sum(r["recall_at_3"] for r in results.values()) / len(results),
        "by_interest": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    with DATASET.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    training = [row for row in rows if row["split"] == "train"]
    held_out = [row for row in rows if row["split"] == "test"]
    model = train(training)

    args.output.mkdir(parents=True, exist_ok=True)
    model_path = args.output / "model.json"
    model_path.write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")

    # Score using the saved artifact, as a future inference caller would.
    saved_model = json.loads(model_path.read_text(encoding="utf-8"))
    report = {"training_attractions": len(training), "test_attractions": len(held_out),
              **evaluate(saved_model, held_out)}
    (args.output / "metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"Trained {len(INTERESTS)} interest classifiers on {len(training)} attractions.")
    print(f"Evaluated on {len(held_out)} held-out attractions.")
    print(f"Mean hit@1: {report['mean_hit_at_1']:.3f}")
    print(f"Mean precision@3: {report['mean_precision_at_3']:.3f}")
    print(f"Mean recall@3: {report['mean_recall_at_3']:.3f}")
    for interest, result in report["by_interest"].items():
        print(f"{interest}: {', '.join(result['top_3'])}")
    print(f"Saved model and metrics to {args.output}")


if __name__ == "__main__":
    main()
