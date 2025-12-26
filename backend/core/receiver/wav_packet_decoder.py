from __future__ import annotations

from typing import Optional, Tuple

import numpy as np

from .fsk_demodulator import FSKConfig, demodulate_audio_to_packet_stream
from .wav_reader import read_wav_mono


def decode_wav_to_packet_stream(
    wav_path: str,
    cfg: Optional[FSKConfig] = None,
) -> Tuple[bytes, int, int]:
    """Read a WAV file, demodulate FSK, return (packet_stream, best_offset, sample_rate)."""
    audio, sr = read_wav_mono(wav_path)

    if cfg is None:
        cfg = FSKConfig(sample_rate=sr)
    else:
        # Keep user-provided parameters, but ensure SR matches WAV
        cfg = FSKConfig(sample_rate=sr, bit_duration=cfg.bit_duration, f0=cfg.f0, f1=cfg.f1)

    data, off = demodulate_audio_to_packet_stream(audio, cfg)
    return data, off, sr
