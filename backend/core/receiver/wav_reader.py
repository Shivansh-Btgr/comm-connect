from __future__ import annotations

import wave
from typing import Tuple

import numpy as np


def read_wav_mono(path: str) -> Tuple[np.ndarray, int]:
    """Read a WAV file and return mono float32 audio in [-1, 1] plus sample rate."""
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if sampwidth == 1:
        # unsigned 8-bit
        x_u8 = np.frombuffer(raw, dtype=np.uint8)
        x = (x_u8.astype(np.float32) - 128.0) / 128.0
    elif sampwidth == 2:
        x_i16 = np.frombuffer(raw, dtype=np.int16)
        x = x_i16.astype(np.float32) / 32768.0
    elif sampwidth == 4:
        # Could be int32 or float32; assume int32 PCM.
        x_i32 = np.frombuffer(raw, dtype=np.int32)
        x = x_i32.astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sampwidth: {sampwidth}")

    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1).astype(np.float32)

    return x.astype(np.float32, copy=False), int(sample_rate)
