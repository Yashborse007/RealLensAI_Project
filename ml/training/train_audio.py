from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import torch
import torch.nn.functional as F
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from torch.utils.data import DataLoader, Dataset

from ml.audio_features import load_audio_log_mel
from ml.config import (
    AUDIO_DECISION_THRESHOLD,
    BATCH_SIZE,
    CHECKPOINT_ROOT,
    EARLY_STOPPING_PATIENCE,
    LEARNING_RATE,
    NUM_EPOCHS,
    RANDOM_SEED,
    TEST_RATIO,
    TRAIN_RATIO,
    VAL_RATIO,
    WEIGHT_DECAY,
    get_torch_device,
)
from ml.datasets.audio_dataset import AudioDeepfakeDataset
from ml.models.audio.aasist_model import AudioSpectrogramClassifier


class _AudioFeatureDataset(Dataset):
    def __init__(self, samples: Sequence[Tuple[str, int]]):
        self.samples = samples

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int):
        file_path, label = self.samples[index]
        features = load_audio_log_mel(file_path)
        return torch.from_numpy(features).unsqueeze(0), torch.tensor(label, dtype=torch.float32)


def _stratified_split(samples: Sequence[Tuple[str, int]], dataset_root: str):
    labels = np.asarray([label for _, label in samples], dtype=np.int64)
    counts = np.bincount(labels, minlength=2)
    if np.any(counts < 10):
        raise ValueError(
            "Audio training requires at least 10 labeled files in each of "
            "datasets/audio/real and datasets/audio/fake to form stratified splits."
        )

    root = Path(dataset_root)
    groups = []
    for file_path, label in samples:
        class_name = "real" if label == 0 else "fake"
        class_root = root / class_name
        relative_path = Path(file_path).relative_to(class_root)
        group_name = relative_path.parts[0] if len(relative_path.parts) > 1 else relative_path.stem
        groups.append(group_name)

    groups = np.asarray(groups, dtype=object)
    if len(np.unique(groups)) < 6:
        raise ValueError("Audio training requires at least 6 distinct recording groups for leakage-safe splits.")

    indices = np.arange(len(samples))
    validation_fraction = VAL_RATIO / (TRAIN_RATIO + VAL_RATIO)
    best_split = None
    best_split_score = float("inf")
    overall_fake_rate = float(labels.mean())
    outer_splitter = GroupShuffleSplit(
        n_splits=64,
        test_size=TEST_RATIO,
        random_state=RANDOM_SEED,
    )
    for train_val_indices, test_indices in outer_splitter.split(indices, labels, groups):
        if set(labels[test_indices]) != {0, 1} or set(labels[train_val_indices]) != {0, 1}:
            continue
        inner_splitter = GroupShuffleSplit(
            n_splits=64,
            test_size=validation_fraction,
            random_state=RANDOM_SEED + 1,
        )
        train_val_groups = groups[train_val_indices]
        for train_indices_local, val_indices_local in inner_splitter.split(
            train_val_indices,
            labels[train_val_indices],
            train_val_groups,
        ):
            train_indices = train_val_indices[train_indices_local]
            val_indices = train_val_indices[val_indices_local]
            if set(labels[train_indices]) != {0, 1} or set(labels[val_indices]) != {0, 1}:
                continue

            proportions = [float(labels[subset].mean()) for subset in (train_indices, val_indices, test_indices)]
            score = sum(abs(proportion - overall_fake_rate) for proportion in proportions)
            if score < best_split_score:
                best_split_score = score
                best_split = (train_indices, val_indices, test_indices)

    if best_split is None:
        raise ValueError(
            "Could not create group-disjoint train/validation/test splits with both labels. "
            "Add more independent recording groups for each class."
        )
    return best_split


def _select_threshold(labels: Sequence[int], probabilities: Sequence[float]) -> float:
    candidates = np.unique(
        np.concatenate(([0.0, AUDIO_DECISION_THRESHOLD, 1.0], probabilities))
    )
    best_threshold = AUDIO_DECISION_THRESHOLD
    best_score = -1.0
    for candidate in candidates:
        predictions = (np.asarray(probabilities) >= candidate).astype(np.int64)
        score = balanced_accuracy_score(labels, predictions)
        if score > best_score or (
            score == best_score
            and abs(candidate - AUDIO_DECISION_THRESHOLD)
            < abs(best_threshold - AUDIO_DECISION_THRESHOLD)
        ):
            best_score = float(score)
            best_threshold = float(candidate)
    return best_threshold


def _metrics(labels: Sequence[int], probabilities: Sequence[float], threshold: float) -> Dict[str, float]:
    predictions = (np.asarray(probabilities) >= threshold).astype(np.int64)
    return {
        "accuracy": float(accuracy_score(labels, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(labels, predictions)),
        "precision_fake": float(precision_score(labels, predictions, zero_division=0)),
        "recall_fake": float(recall_score(labels, predictions, zero_division=0)),
        "f1_fake": float(f1_score(labels, predictions, zero_division=0)),
        "roc_auc": float(roc_auc_score(labels, probabilities)),
    }


def _run_epoch(model, loader, device, optimizer=None, positive_weight: float = 1.0):
    training = optimizer is not None
    model.train(training)
    total_loss = 0.0
    labels_all: List[int] = []
    probabilities_all: List[float] = []

    for features, labels in loader:
        features = features.to(device)
        labels = labels.to(device)
        if training:
            optimizer.zero_grad(set_to_none=True)

        with torch.set_grad_enabled(training):
            probabilities = model(features).reshape(-1).clamp(1e-6, 1.0 - 1e-6)
            losses = F.binary_cross_entropy(probabilities, labels, reduction="none")
            weights = torch.where(labels == 1, positive_weight, 1.0)
            loss = (losses * weights).mean()
            if training:
                loss.backward()
                optimizer.step()

        total_loss += float(loss.item()) * labels.shape[0]
        labels_all.extend(labels.detach().cpu().to(torch.int64).tolist())
        probabilities_all.extend(probabilities.detach().cpu().tolist())

    return total_loss / max(1, len(loader.dataset)), labels_all, probabilities_all


def train_audio_model(
    dataset_root: str,
    checkpoint_dir: str | None = None,
    epochs: int = NUM_EPOCHS,
    batch_size: int = BATCH_SIZE,
):
    """Train the inference-compatible CNN from labeled `real/` and `fake/` folders."""
    dataset = AudioDeepfakeDataset(dataset_root)
    if not dataset.samples:
        raise ValueError(f"No supported audio files found under '{dataset_root}'.")

    train_indices, val_indices, test_indices = _stratified_split(dataset.samples, dataset_root)
    train_samples = [dataset.samples[index] for index in train_indices]
    val_samples = [dataset.samples[index] for index in val_indices]
    test_samples = [dataset.samples[index] for index in test_indices]

    train_loader = DataLoader(_AudioFeatureDataset(train_samples), batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(_AudioFeatureDataset(val_samples), batch_size=batch_size, shuffle=False)
    test_loader = DataLoader(_AudioFeatureDataset(test_samples), batch_size=batch_size, shuffle=False)

    positive_count = sum(label for _, label in train_samples)
    negative_count = len(train_samples) - positive_count
    positive_weight = negative_count / max(positive_count, 1)

    torch.manual_seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)
    device = torch.device(get_torch_device())
    model = AudioSpectrogramClassifier().to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)

    best_val_loss = float("inf")
    best_val_balanced_accuracy = -1.0
    best_threshold = AUDIO_DECISION_THRESHOLD
    best_state = None
    best_epoch = 0
    stale_epochs = 0

    for epoch in range(1, epochs + 1):
        _run_epoch(model, train_loader, device, optimizer, positive_weight)
        val_loss, val_labels, val_probabilities = _run_epoch(model, val_loader, device)
        val_threshold = _select_threshold(val_labels, val_probabilities)
        val_metrics = _metrics(val_labels, val_probabilities, val_threshold)
        print(
            f"epoch {epoch}/{epochs}: val_loss={val_loss:.4f}, "
            f"val_balanced_accuracy={val_metrics['balanced_accuracy']:.4f}, "
            f"threshold={val_threshold:.4f}"
        )

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_val_balanced_accuracy = val_metrics["balanced_accuracy"]
            best_threshold = val_threshold
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
            best_epoch = epoch
            stale_epochs = 0
        else:
            stale_epochs += 1
            if stale_epochs >= EARLY_STOPPING_PATIENCE:
                break

    if best_state is None:
        raise RuntimeError("Audio training did not produce a validated checkpoint.")

    model.load_state_dict(best_state)
    test_loss, test_labels, test_probabilities = _run_epoch(model, test_loader, device)
    test_metrics = _metrics(test_labels, test_probabilities, best_threshold)
    output_dir = Path(checkpoint_dir) if checkpoint_dir else CHECKPOINT_ROOT / "audio"
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output_dir / "best_model.pth"
    temporary_path = checkpoint_path.with_name(f"{checkpoint_path.name}.tmp")
    torch.save(
        {
            "model_state_dict": best_state,
            "model_format": "spectrogram-cnn-v1",
            "threshold": best_threshold,
            "epoch": best_epoch,
            "validation_loss": best_val_loss,
            "validation_balanced_accuracy": best_val_balanced_accuracy,
            "test_loss": test_loss,
            "test_metrics": test_metrics,
            "preprocessing": {
                "sample_rate": 22050,
                "mel_bins": 128,
                "max_duration_seconds": 30,
                "split_seed": RANDOM_SEED,
            },
        },
        temporary_path,
    )
    os.replace(temporary_path, checkpoint_path)

    return {
        "status": "COMPLETED",
        "checkpoint": str(checkpoint_path),
        "best_epoch": best_epoch,
        "validation_loss": best_val_loss,
        "validation_balanced_accuracy": best_val_balanced_accuracy,
        "threshold": best_threshold,
        "test_loss": test_loss,
        "test_metrics": test_metrics,
    }


def main():
    parser = argparse.ArgumentParser(description="Train the RealLens audio deepfake classifier.")
    parser.add_argument(
        "--dataset-root",
        default=str(Path(__file__).resolve().parents[2] / "ai-service" / "datasets" / "audio"),
        help="Folder containing labeled real/ and fake/ audio subfolders.",
    )
    parser.add_argument("--epochs", type=int, default=NUM_EPOCHS)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--checkpoint-dir", default=None)
    args = parser.parse_args()
    print(train_audio_model(args.dataset_root, args.checkpoint_dir, args.epochs, args.batch_size))


if __name__ == "__main__":
    main()
