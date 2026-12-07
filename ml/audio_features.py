from __future__ import annotations

import librosa
import numpy as np

from ml.config import AUDIO_SAMPLE_RATE


AUDIO_MODEL_SAMPLE_RATE = 22050
AUDIO_MODEL_MAX_SECONDS = 30
AUDIO_MODEL_MEL_BINS = 128


def waveform_to_log_mel(waveform: np.ndarray, sample_rate: int) -> np.ndarray:
    """Create the fixed-size log-mel input shared by audio training and inference."""
    target_samples = int(sample_rate * AUDIO_MODEL_MAX_SECONDS)
    waveform = np.asarray(waveform, dtype=np.float32)[:target_samples]
    if waveform.size < target_samples:
        waveform = np.pad(waveform, (0, target_samples - waveform.size))

    if sample_rate != AUDIO_MODEL_SAMPLE_RATE:
        waveform = librosa.resample(
            waveform,
            orig_sr=sample_rate,
            target_sr=AUDIO_MODEL_SAMPLE_RATE,
        )

    mel = librosa.feature.melspectrogram(
        y=waveform,
        sr=AUDIO_MODEL_SAMPLE_RATE,
        n_mels=AUDIO_MODEL_MEL_BINS,
    )
    return librosa.power_to_db(mel, ref=np.max).astype(np.float32)


def load_audio_log_mel(file_path: str) -> np.ndarray:
    waveform, sample_rate = librosa.load(
        file_path,
        sr=AUDIO_SAMPLE_RATE,
        mono=True,
    )
    if waveform.size == 0:
        raise ValueError(f"Audio file '{file_path}' contains no readable samples.")
    return waveform_to_log_mel(waveform, sample_rate)
