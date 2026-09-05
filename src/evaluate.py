"""Metrics and plots for Phase 1 binary default-risk models."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


def evaluate_probabilities(y_true, probabilities, threshold: float = 0.5) -> dict:
    """Calculate required discrimination, threshold, and KS metrics."""
    y_true = np.asarray(y_true)
    probabilities = np.asarray(probabilities)
    predictions = (probabilities >= threshold).astype(int)
    fpr, tpr, _ = roc_curve(y_true, probabilities)
    return {
        "threshold": threshold,
        "roc_auc": float(roc_auc_score(y_true, probabilities)),
        "pr_auc": float(average_precision_score(y_true, probabilities)),
        "precision": float(precision_score(y_true, predictions, zero_division=0)),
        "recall": float(recall_score(y_true, predictions, zero_division=0)),
        "f1": float(f1_score(y_true, predictions, zero_division=0)),
        "brier_score": float(brier_score_loss(y_true, probabilities)),
        "ks_statistic": float(np.max(tpr - fpr)),
        "confusion_matrix": confusion_matrix(y_true, predictions, labels=[0, 1]).tolist(),
    }


def save_evaluation_plots(y_true, probabilities, model_name: str, output_dir: str | Path) -> None:
    """Save ROC, PR, threshold confusion matrix, and probability distributions."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    y_true = np.asarray(y_true)
    probabilities = np.asarray(probabilities)
    predictions = (probabilities >= 0.5).astype(int)

    fpr, tpr, _ = roc_curve(y_true, probabilities)
    plt.figure(figsize=(6, 5))
    plt.plot(fpr, tpr, label=f"ROC-AUC = {roc_auc_score(y_true, probabilities):.3f}")
    plt.plot([0, 1], [0, 1], "k--", linewidth=1)
    plt.xlabel("False positive rate")
    plt.ylabel("True positive rate")
    plt.title(f"{model_name} ROC curve")
    plt.legend(loc="lower right")
    plt.tight_layout()
    plt.savefig(output / f"{model_name}_roc.png", dpi=150)
    plt.close()

    precision, recall, _ = precision_recall_curve(y_true, probabilities)
    plt.figure(figsize=(6, 5))
    plt.plot(recall, precision, label=f"PR-AUC = {average_precision_score(y_true, probabilities):.3f}")
    plt.xlabel("Recall")
    plt.ylabel("Precision")
    plt.title(f"{model_name} precision-recall curve")
    plt.legend(loc="best")
    plt.tight_layout()
    plt.savefig(output / f"{model_name}_pr.png", dpi=150)
    plt.close()

    matrix = confusion_matrix(y_true, predictions, labels=[0, 1])
    plt.figure(figsize=(5, 4))
    plt.imshow(matrix, cmap="Blues")
    plt.xticks([0, 1], ["Predicted 0", "Predicted 1"])
    plt.yticks([0, 1], ["Actual 0", "Actual 1"])
    for row in range(2):
        for column in range(2):
            plt.text(column, row, str(matrix[row, column]), ha="center", va="center")
    plt.title(f"{model_name} confusion matrix (0.50 threshold)")
    plt.tight_layout()
    plt.savefig(output / f"{model_name}_confusion_matrix.png", dpi=150)
    plt.close()

    plt.figure(figsize=(6, 5))
    plt.hist(probabilities[y_true == 0], bins=30, alpha=0.65, label="TARGET=0", density=True)
    plt.hist(probabilities[y_true == 1], bins=30, alpha=0.65, label="TARGET=1", density=True)
    plt.xlabel("Predicted probability")
    plt.ylabel("Density")
    plt.title(f"{model_name} probability distribution")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output / f"{model_name}_probability_distribution.png", dpi=150)
    plt.close()


def save_metrics(metrics: dict, output_path: str | Path) -> None:
    Path(output_path).write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n")
