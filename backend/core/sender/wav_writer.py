from __future__ import annotations

import wave
from typing import Union

import numpy as np


def write_wav_mono_16bit(path: str, audio: Union[np.ndarray, list[float]], sample_rate: int) -> str:
    """Write mono 16-bit PCM WAV.

    Args:
        path: Output .wav path.
        audio: Float audio samples (recommended -1..1).
        sample_rate: Sample rate in Hz.

    Returns:
        path
    """
    x = np.asarray(audio, dtype=np.float32)
    if x.ndim != 1:
        raise ValueError("audio must be mono (1D)")
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")

    # Clip and convert to int16 PCM
    x = np.clip(x, -1.0, 1.0)
    pcm = (x * 32767.0).astype(np.int16)

    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # int16
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm.tobytes())

    return path
