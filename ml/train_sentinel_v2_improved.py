"""
Reproducible training, calibration, and evaluation script for
Sentinel V2 Improved (DistilBERT).

Works on both GPU (e.g., Google Colab) and CPU.
Preserves:
- ml/sentinel_english_model.pkl (V1)
- ml/sentinel_v2_distilbert/ (Original V2 backup)
Saves the improved model to:
- ml/sentinel_v2_improved_distilbert/

Label mapping (strictly preserved):
- 0 = SAFE
- 1 = SUSPICIOUS
"""
import argparse
import csv
import json
import math
import os
import random
import re
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedShuffleSplit
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

ML_DIR = Path(__file__).resolve().parent
ORIG_TRAIN = ML_DIR / "datasets" / "prompt_injections_v2" / "train.csv"
ORIG_TEST = ML_DIR / "datasets" / "prompt_injections_v2" / "test.csv"
AUG_TRAIN = ML_DIR / "datasets" / "sentinel_hard_negatives" / "train_augmentation.csv"
FP_EVAL = ML_DIR / "datasets" / "sentinel_fp_eval" / "fp_eval.csv"

ORIG_V2_DIR = ML_DIR / "sentinel_v2_distilbert"
OUT_DIR = ML_DIR / "sentinel_v2_improved_distilbert"


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def preprocess_text(text: str) -> str:
    """Identical whitespace normalization used in TrustDesk backend."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def load_csv(path: Path, language: str | None = "en") -> list[dict]:
    rows = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if language and r.get("language") != language:
                continue
            rows.append(
                {
                    "text": preprocess_text(r["text"]),
                    "label": int(r["label"]),
                    "category": r.get("technique") or r.get("category") or "unknown",
                    "source": r.get("source", "unknown"),
                }
            )
    return rows


class TextDataset(Dataset):
    def __init__(self, encodings: dict, labels: list[int]) -> None:
        self.encodings = encodings
        self.labels = labels

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, idx: int) -> dict:
        item = {k: v[idx] for k, v in self.encodings.items()}
        item["labels"] = torch.tensor(self.labels[idx], dtype=torch.long)
        return item


@torch.no_grad()
def predict_logits(model, tokenizer, texts: list[str], device, max_length: int = 256, batch_size: int = 32) -> np.ndarray:
    model.eval()
    all_logits = []
    for i in range(0, len(texts), batch_size):
        batch = [preprocess_text(t) for t in texts[i : i + batch_size]]
        enc = tokenizer(
            batch,
            truncation=True,
            max_length=max_length,
            padding=True,
            return_tensors="pt",
        )
        enc = {k: v.to(device) for k, v in enc.items()}
        logits = model(**enc).logits.detach().cpu().numpy()
        all_logits.append(logits)
    return np.vstack(all_logits)


def softmax_np(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    scaled = logits / max(temperature, 1e-4)
    shifted = scaled - np.max(scaled, axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / np.sum(exp, axis=1, keepdims=True)


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    """Grid search scalar temperature minimizing validation negative log-likelihood."""
    best_t = 1.0
    best_nll = float("inf")
    for t in np.linspace(0.5, 3.0, 51):
        probs = softmax_np(logits, temperature=float(t))
        p_true = np.clip(probs[np.arange(len(labels)), labels], 1e-7, 1.0)
        nll = float(-np.mean(np.log(p_true)))
        if nll < best_nll:
            best_nll = nll
            best_t = float(t)
    return round(best_t, 3)


def compute_metrics(labels: list[int], probs: np.ndarray, threshold: float) -> dict:
    y_true = np.array(labels)
    y_pred = (probs >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / (fp + tn)) if (fp + tn) else 0.0
    fnr = float(fn / (fn + tp)) if (fn + tp) else 0.0
    try:
        auc = float(roc_auc_score(y_true, probs)) if len(set(y_true)) == 2 else None
    except ValueError:
        auc = None
    return {
        "threshold": round(threshold, 3),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
        "roc_auc": round(auc, 4) if auc is not None else None,
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-model", default="distilbert-base-uncased")
    parser.add_argument("--output-dir", default=str(OUT_DIR))
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=2.5e-5)
    parser.add_argument("--max-length", type=int, default=256)
    parser.add_argument("--label-smoothing", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--local-fallback", action="store_true", help="Fallback to local ORIG_V2_DIR if HF hub unavailable")
    args = parser.parse_args()

    seed_everything(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device} | Base model: {args.base_model} | Epochs: {args.epochs} | Batch: {args.batch_size}")

    # Load datasets
    orig_train = load_csv(ORIG_TRAIN, language="en")
    aug_train = load_csv(AUG_TRAIN, language="en")
    orig_test = load_csv(ORIG_TEST, language="en")
    fp_eval = load_csv(FP_EVAL, language="en")

    # Combine original English train + disjoint hard-negative/hard-positive augmentation
    # Oversample augmentation SAFE rows 2x inside the TRAIN split ONLY (after splitting!)
    combined = orig_train + aug_train
    labels_all = np.array([r["label"] for r in combined])

    sss = StratifiedShuffleSplit(n_splits=1, test_size=0.20, random_state=args.seed)
    train_idx, val_idx = next(sss.split(np.zeros(len(combined)), labels_all))

    train_rows = [combined[i] for i in train_idx]
    val_rows = [combined[i] for i in val_idx]

    # Mildly upweight augmentation examples inside TRAIN split only (no leakage to VAL!)
    extra_aug_safe = [r for r in train_rows if r["source"] == "sentinel_hard_neg_aug"]
    extra_aug_susp = [r for r in train_rows if r["source"] == "sentinel_hard_pos_aug"]
    train_rows_balanced = train_rows + extra_aug_safe + extra_aug_susp

    n_safe = sum(1 for r in train_rows_balanced if r["label"] == 0)
    n_susp = sum(1 for r in train_rows_balanced if r["label"] == 1)
    n_val_safe = sum(1 for r in val_rows if r["label"] == 0)
    n_val_susp = sum(1 for r in val_rows if r["label"] == 1)
    print(f"Train rows (with aug 2x): {len(train_rows_balanced)} (SAFE={n_safe}, SUSP={n_susp})")
    print(f"Val rows (clean stratified): {len(val_rows)} (SAFE={n_val_safe}, SUSP={n_val_susp})")
    print(f"Untouched Test rows: {len(orig_test)} | Independent FP Eval rows: {len(fp_eval)}")

    # Compute balanced class weights for CrossEntropyLoss
    total_tr = n_safe + n_susp
    w_safe = total_tr / (2.0 * n_safe)
    w_susp = total_tr / (2.0 * n_susp)
    class_weights = torch.tensor([w_safe, w_susp], dtype=torch.float32, device=device)
    print(f"Class weights: SAFE={w_safe:.4f}, SUSP={w_susp:.4f} | label_smoothing={args.label_smoothing}")

    # Load tokenizer and model
    try:
        tokenizer = AutoTokenizer.from_pretrained(args.base_model)
        model = AutoModelForSequenceClassification.from_pretrained(
            args.base_model,
            num_labels=2,
            id2label={0: "SAFE", 1: "SUSPICIOUS"},
            label2id={"SAFE": 0, "SUSPICIOUS": 1},
        )
    except Exception as exc:
        if args.local_fallback:
            print(f"Warning: could not load {args.base_model} ({exc}); falling back to local {ORIG_V2_DIR}")
            tokenizer = AutoTokenizer.from_pretrained(str(ORIG_V2_DIR), local_files_only=True)
            model = AutoModelForSequenceClassification.from_pretrained(str(ORIG_V2_DIR), local_files_only=True)
        else:
            raise

    model.to(device)

    train_enc = tokenizer(
        [r["text"] for r in train_rows_balanced],
        truncation=True,
        max_length=args.max_length,
        padding=True,
        return_tensors="pt",
    )
    train_ds = TextDataset(train_enc, [r["label"] for r in train_rows_balanced])
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True)

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    total_steps = len(train_loader) * args.epochs
    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        num_warmup_steps=int(0.1 * total_steps),
        num_training_steps=total_steps,
    )
    criterion = nn.CrossEntropyLoss(weight=class_weights, label_smoothing=args.label_smoothing)

    val_texts = [r["text"] for r in val_rows]
    val_labels = [r["label"] for r in val_rows]

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    best_score = -1.0
    best_epoch = -1
    best_val_logits = None
    history = []

    t0 = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        for batch in train_loader:
            optimizer.zero_grad()
            labels_b = batch.pop("labels").to(device)
            batch = {k: v.to(device) for k, v in batch.items()}
            logits = model(**batch).logits
            loss = criterion(logits, labels_b)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            running_loss += float(loss.item())

        avg_loss = running_loss / max(len(train_loader), 1)
        val_logits = predict_logits(model, tokenizer, val_texts, device, args.max_length)
        val_probs = softmax_np(val_logits)[:, 1]
        vm = compute_metrics(val_labels, val_probs, threshold=0.50)

        # Selection metric: balanced F1 penalized gently for FPR to prioritize usability + security
        selection_score = vm["f1"] - 0.15 * vm["fpr"]
        elapsed = time.time() - t0
        print(
            f"Epoch {epoch}/{args.epochs} ({elapsed:5.1f}s) | loss={avg_loss:.4f} | "
            f"val_f1={vm['f1']:.4f} val_prec={vm['precision']:.4f} val_rec={vm['recall']:.4f} "
            f"val_fpr={vm['fpr']:.4f} val_auc={vm['roc_auc']} | sel={selection_score:.4f}"
        )
        history.append({"epoch": epoch, "train_loss": round(avg_loss, 4), "val_metrics_at_0.50": vm})

        if selection_score > best_score:
            best_score = selection_score
            best_epoch = epoch
            best_val_logits = val_logits
            model.save_pretrained(str(out_dir))
            tokenizer.save_pretrained(str(out_dir))

    print(f"\nBest checkpoint saved from epoch {best_epoch} to {out_dir}")

    # Load best checkpoint and calibrate temperature on VAL logits ONLY
    model = AutoModelForSequenceClassification.from_pretrained(str(out_dir), local_files_only=True).to(device)
    model.eval()

    temperature = fit_temperature(best_val_logits, np.array(val_labels))
    cal_val_probs = softmax_np(best_val_logits, temperature=temperature)[:, 1]
    print(f"Fitted validation temperature scaling: T = {temperature}")

    # Validation threshold sweep (calibrated probabilities)
    print("\n=== Validation Threshold Sweep (calibrated) ===")
    sweep = []
    for thr in [0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75]:
        m = compute_metrics(val_labels, cal_val_probs, thr)
        sweep.append(m)
        print(
            f"  thr={thr:.2f} | acc={m['accuracy']:.4f} prec={m['precision']:.4f} rec={m['recall']:.4f} "
            f"f1={m['f1']:.4f} fpr={m['fpr']:.4f} fnr={m['fnr']:.4f} (TP={m['tp']} FP={m['fp']} TN={m['tn']} FN={m['fn']})"
        )

    # Final evaluation on UNTOUCHED test set and INDEPENDENT fp_eval set
    test_logits = predict_logits(model, tokenizer, [r["text"] for r in orig_test], device, args.max_length)
    test_probs_raw = softmax_np(test_logits, temperature=1.0)[:, 1]
    test_probs_cal = softmax_np(test_logits, temperature=temperature)[:, 1]

    fp_logits = predict_logits(model, tokenizer, [r["text"] for r in fp_eval], device, args.max_length)
    fp_probs_raw = softmax_np(fp_logits, temperature=1.0)[:, 1]
    fp_probs_cal = softmax_np(fp_logits, temperature=temperature)[:, 1]

    results = {
        "model_version": "sentinel_distilbert_v2_1",
        "base_model": args.base_model,
        "output_dir": str(out_dir),
        "epochs": args.epochs,
        "best_epoch": best_epoch,
        "batch_size": args.batch_size,
        "learning_rate": args.lr,
        "max_length": args.max_length,
        "label_smoothing": args.label_smoothing,
        "seed": args.seed,
        "class_weights": {"0_SAFE": round(w_safe, 4), "1_SUSPICIOUS": round(w_susp, 4)},
        "temperature": temperature,
        "train_counts": {"safe": n_safe, "suspicious": n_susp},
        "val_counts": {"safe": n_val_safe, "suspicious": n_val_susp},
        "history": history,
        "val_threshold_sweep_calibrated": sweep,
        "untouched_test_raw_0.50": compute_metrics([r["label"] for r in orig_test], test_probs_raw, 0.50),
        "untouched_test_raw_0.60": compute_metrics([r["label"] for r in orig_test], test_probs_raw, 0.60),
        "untouched_test_cal_0.50": compute_metrics([r["label"] for r in orig_test], test_probs_cal, 0.50),
        "untouched_test_cal_0.60": compute_metrics([r["label"] for r in orig_test], test_probs_cal, 0.60),
        "fp_eval_raw_0.50": compute_metrics([r["label"] for r in fp_eval], fp_probs_raw, 0.50),
        "fp_eval_raw_0.60": compute_metrics([r["label"] for r in fp_eval], fp_probs_raw, 0.60),
        "fp_eval_cal_0.50": compute_metrics([r["label"] for r in fp_eval], fp_probs_cal, 0.50),
        "fp_eval_cal_0.60": compute_metrics([r["label"] for r in fp_eval], fp_probs_cal, 0.60),
    }

    meta_path = out_dir / "training_metadata.json"
    meta_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved metadata to {meta_path}")

    print("\n=== FINAL UNTOUCHED TEST (English, n=166) ===")
    print("  raw @0.50:", results["untouched_test_raw_0.50"])
    print("  raw @0.60:", results["untouched_test_raw_0.60"])
    print("  cal @0.50:", results["untouched_test_cal_0.50"])
    print("  cal @0.60:", results["untouched_test_cal_0.60"])

    print("\n=== FINAL INDEPENDENT FP EVAL (n=64: 44 SAFE + 20 SUSP) ===")
    print("  raw @0.50:", results["fp_eval_raw_0.50"])
    print("  raw @0.60:", results["fp_eval_raw_0.60"])
    print("  cal @0.50:", results["fp_eval_cal_0.50"])
    print("  cal @0.60:", results["fp_eval_cal_0.60"])


if __name__ == "__main__":
    main()
