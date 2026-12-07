import pytest
import numpy as np
import torch

from ml.training import train_audio as audio_training
from ml.training.train_audio import _select_threshold, _stratified_split, train_audio_model


def test_audio_split_keeps_real_and_fake_in_each_partition():
    dataset_root = "/dataset/audio"
    samples = [
        (f"{dataset_root}/real/speaker-{index}/clip.wav", 0)
        for index in range(20)
    ]
    samples.extend(
        (f"{dataset_root}/fake/speaker-{index}/clip.wav", 1)
        for index in range(20)
    )

    train_indices, val_indices, test_indices = _stratified_split(samples, dataset_root)

    assert set(train_indices).isdisjoint(val_indices)
    assert set(train_indices).isdisjoint(test_indices)
    assert set(val_indices).isdisjoint(test_indices)
    for indices in (train_indices, val_indices, test_indices):
        labels = {samples[index][1] for index in indices}
        assert labels == {0, 1}
    partitions = [
        {samples[index][0].split("/")[4] for index in indices}
        for indices in (train_indices, val_indices, test_indices)
    ]
    assert partitions[0].isdisjoint(partitions[1])
    assert partitions[0].isdisjoint(partitions[2])
    assert partitions[1].isdisjoint(partitions[2])


def test_audio_threshold_is_selected_from_validation_scores():
    threshold = _select_threshold([0, 0, 1, 1], [0.1, 0.5, 0.6, 0.9])

    assert threshold == pytest.approx(0.6)


def test_audio_training_refuses_empty_unlabeled_dataset(tmp_path):
    with pytest.raises(ValueError, match="No supported audio files"):
        train_audio_model(str(tmp_path))


def test_audio_training_writes_inference_compatible_checkpoint(tmp_path, monkeypatch):
    dataset_root = tmp_path / "audio"
    for label in ("real", "fake"):
        label_dir = dataset_root / label
        label_dir.mkdir(parents=True)
        for index in range(20):
            (label_dir / f"{label}-{index}.wav").touch()

    monkeypatch.setattr(
        audio_training,
        "load_audio_log_mel",
        lambda file_path: np.full(
            (128, 64),
            1.0 if "fake" in file_path else -1.0,
            dtype=np.float32,
        ),
    )
    checkpoint_dir = tmp_path / "checkpoint"

    result = train_audio_model(
        str(dataset_root),
        checkpoint_dir=str(checkpoint_dir),
        epochs=1,
        batch_size=8,
    )

    checkpoint = torch.load(result["checkpoint"], map_location="cpu")
    assert result["status"] == "COMPLETED"
    assert "balanced_accuracy" in result["test_metrics"]
    assert checkpoint["model_format"] == "spectrogram-cnn-v1"
    assert "conv.0.weight" in checkpoint["model_state_dict"]
