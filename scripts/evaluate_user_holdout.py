"""
AegisAI - Independent User Holdout Evaluation Script for NLP Disaster Classifier.

Loads candidate evaluation samples from data/nlp/user_holdout.csv, runs inference
using the trained disaster_nlp_pipeline.joblib model, and generates a full
evaluation report including Accuracy, Per-Class Precision/Recall/F1, and Macro F1.
"""

import csv
import sys
from pathlib import Path

# Add project root and backend to sys.path
root_dir = Path(__file__).resolve().parent.parent
backend_dir = root_dir / "backend"
sys.path.insert(0, str(backend_dir))

import joblib
import numpy as np
from sklearn.metrics import classification_report, accuracy_score, f1_score


def main():
    print("=" * 70)
    print("AegisAI - NLP Disaster Classifier: Operator Holdout Evaluation")
    print("=" * 70)

    csv_path = root_dir / "data" / "nlp" / "user_holdout.csv"
    model_path = (
        backend_dir
        / "app"
        / "modules"
        / "ai"
        / "nlp"
        / "models"
        / "disaster_nlp_pipeline.joblib"
    )

    if not csv_path.exists():
        print(f"Error: {csv_path} does not exist.")
        sys.exit(1)

    if not model_path.exists():
        print(f"Error: Trained model not found at {model_path}.")
        sys.exit(1)

    # 1. Parse CSV
    texts = []
    labels = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            first_col = row[0].strip()
            if first_col.startswith("#") or first_col.lower() == "text":
                continue
            if len(row) >= 2:
                text = row[0].strip()
                label = row[1].strip().upper()
                if text and label:
                    texts.append(text)
                    labels.append(label)

    if len(texts) < 5:
        print(f"\nFound only {len(texts)} sample(s) in {csv_path}.")
        print("Please add at least 30-50 real emergency sentences to obtain statistically valid metrics.")
        print("Format per line: \"<emergency text>\",<LABEL>")
        print("Allowed labels: FLOOD, FIRE, EARTHQUAKE, LANDSLIDE, CYCLONE, BUILDING_COLLAPSE, ROAD_ACCIDENT, INDUSTRIAL_ACCIDENT, OTHER\n")
        if len(texts) == 0:
            sys.exit(0)

    print(f"\n[1/3] Loaded {len(texts)} evaluation sentences from {csv_path}.")

    # 2. Load model
    print(f"[2/3] Loading trained pipeline from {model_path}...")
    pipeline = joblib.load(model_path)
    print(f"      Pipeline type: {type(pipeline)}")
    clf = pipeline.named_steps.get("clf")
    print(f"      Estimator: {type(clf)}")

    # 3. Predict & Score
    print("[3/3] Running evaluation...\n")
    preds = pipeline.predict(texts)

    acc = accuracy_score(labels, preds)
    macro_f1 = f1_score(labels, preds, average="macro", zero_division=0)
    weighted_f1 = f1_score(labels, preds, average="weighted", zero_division=0)

    print("-" * 70)
    print(f"Overall Accuracy:  {acc * 100:.2f}% ({np.sum(np.array(labels) == np.array(preds))}/{len(labels)})")
    print(f"Macro F1 Score:    {macro_f1:.4f}")
    print(f"Weighted F1 Score: {weighted_f1:.4f}")
    print("-" * 70)
    print("\nDetailed Per-Class Performance:")
    print(classification_report(labels, preds, zero_division=0))
    print("=" * 70)


if __name__ == "__main__":
    main()
