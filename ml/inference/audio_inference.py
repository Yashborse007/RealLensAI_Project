from __future__ import annotations

import time
from typing import Any, Dict, Optional, Tuple

import librosa
import numpy as np
import torch

from ml.config import AUDIO_DECISION_THRESHOLD, AUDIO_MODEL_PATH, AUDIO_SAMPLE_RATE, get_torch_device
from ml.audio_features import waveform_to_log_mel
from ml.models.audio.aasist_model import AASISTAudioDetector, AudioSpectrogramClassifier
from utils.logging_utils import logger


def _load_and_validate_audio(file_path: str) -> Tuple[np.ndarray, int]:
    try:
        try:
            # Modern librosa default (soxr_hq / fast and high quality)
            waveform, sample_rate = librosa.load(file_path, sr=AUDIO_SAMPLE_RATE, mono=True)
        except Exception:
            # Fallback to kaiser_fast or scipy if needed
            waveform, sample_rate = librosa.load(file_path, sr=AUDIO_SAMPLE_RATE, mono=True, res_type="kaiser_fast")
    except Exception as exc:  # pragma: no cover - runtime validation path
        raise ValueError(f"Could not read audio file '{file_path}': {exc}")

    if waveform is None or waveform.size == 0:
        raise ValueError(f"Audio file '{file_path}' did not contain readable samples.")

    waveform = np.nan_to_num(waveform, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    if not np.isfinite(waveform).all():
        waveform = np.nan_to_num(waveform)

    if waveform.std() < 1e-6:
        raise ValueError(f"Audio file '{file_path}' is effectively silent; no meaningful audio signal was detected.")

    return waveform, int(sample_rate)


def predict_audio_probability(
    file_path: str,
    model: Optional[AASISTAudioDetector] = None,
    threshold: Optional[float] = None,
) -> Dict[str, Any]:
    """Run the configured audio classifier without heuristic fallback predictions."""
    started_at = time.perf_counter()
    decision_threshold = AUDIO_DECISION_THRESHOLD if threshold is None else float(threshold)
    try:
        waveform, sample_rate = _load_and_validate_audio(file_path)
    except ValueError as exc:
        return {
            "success": False,
            "audio_available": False,
            "media_type": "audio",
            "prediction": {"label": "UNKNOWN", "confidence": 0.0},
            "label": "UNKNOWN",
            "confidence": 0.0,
            "duration": 0.0,
            "sample_rate": 0,
            "processing_time_ms": int((time.perf_counter() - started_at) * 1000),
            "status": "INVALID_AUDIO",
            "model": "audio-model-unavailable",
            "threshold": float(decision_threshold),
            "message": str(exc),
        }

    duration = float(round(len(waveform) / sample_rate, 4))
    if model is None:
        try:
            checkpoint = torch.load(AUDIO_MODEL_PATH, map_location="cpu")
            state_dict = checkpoint.get("model_state_dict", checkpoint)
            if threshold is None and isinstance(checkpoint, dict):
                decision_threshold = float(checkpoint.get("threshold", decision_threshold))
            if "conv.0.weight" in state_dict:
                model = AudioSpectrogramClassifier()
                model.load_state_dict(state_dict)
                model.eval()
                model_format = "spectrogram-cnn"
            else:
                model = AASISTAudioDetector()
                load_status = model.load_checkpoint(AUDIO_MODEL_PATH)
                if not load_status.get("success"):
                    model = None
                model_format = "aasist"
        except (OSError, RuntimeError, TypeError, AttributeError) as exc:
            model = None
            logger.warning("Audio checkpoint could not be loaded (%s)", type(exc).__name__)
    else:
        model_format = "spectrogram-cnn" if isinstance(model, AudioSpectrogramClassifier) else "aasist"

    if model is None:
        return {
            "success": True,
            "audio_available": True,
            "media_type": "audio",
            "prediction": {"label": "UNKNOWN", "confidence": 0.0},
            "label": "UNKNOWN",
            "confidence": 0.0,
            "duration": duration,
            "sample_rate": int(sample_rate),
            "processing_time_ms": int((time.perf_counter() - started_at) * 1000),
            "status": "MODEL_NOT_AVAILABLE",
            "model": "audio-model-unavailable",
            "threshold": float(decision_threshold),
            "message": "Audio was decoded, but no compatible trained audio checkpoint is available. No REAL/FAKE prediction was made.",
        }
    model = model.to(get_torch_device())

    if model_format == "spectrogram-cnn":
        log_mel = waveform_to_log_mel(waveform, sample_rate)
        tensor = torch.from_numpy(log_mel.astype(np.float32)).unsqueeze(0).unsqueeze(0).to(get_torch_device())
        with torch.no_grad():
            probability = float(model(tensor).squeeze().item())
        model_name = "AudioSpectrogramClassifier"
    else:
        max_len = int(sample_rate * 10)
        waveform = waveform[:max_len]
        if waveform.shape[0] < max_len:
            waveform = np.pad(waveform, (0, max_len - waveform.shape[0]), mode="constant")
        tensor = torch.from_numpy(waveform.astype(np.float32)).unsqueeze(0).unsqueeze(0).to(get_torch_device())
        with torch.no_grad():
            probability = float(torch.sigmoid(model(tensor)).squeeze(0).item())
        model_name = "AASIST"

    probability = float(np.clip(probability, 0.0, 1.0))
    label = "FAKE" if probability >= decision_threshold else "REAL"
    confidence = probability if label == "FAKE" else 1.0 - probability

    return {
        "success": True,
        "audio_available": True,
        "media_type": "audio",
        "prediction": {
            "label": label,
            "confidence": float(max(0.0, min(1.0, confidence))),
        },
        "label": label,
        "confidence": float(max(0.0, min(1.0, confidence))),
        "duration": duration,
        "sample_rate": int(sample_rate),
        "processing_time_ms": int((time.perf_counter() - started_at) * 1000),
        "status": "COMPLETED",
        "model": model_name,
        "threshold": float(decision_threshold),
        "message": "Model score is not statistically calibrated and should not be treated as proof of deepfake activity.",
    }
