from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

import numpy as np


@dataclass(frozen=True, slots=True)
class FSKConfig:
    sample_rate: int = 44100
    bit_duration: float = 0.01
    f0: float = 1200.0
    f1: float = 2200.0
    peak: float = 0.9  # target peak after conditioning
    soft_clip_drive: float = 2.0
    fade_ms: float = 5.0


def bytes_to_bits(data: bytes) -> np.ndarray:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data must be bytes-like")
    b = np.frombuffer(bytes(data), dtype=np.uint8)
    # MSB-first bits
    return np.unpackbits(b, bitorder="big")


def _apply_fade(audio: np.ndarray, sample_rate: int, fade_ms: float) -> np.ndarray:
    if fade_ms <= 0:
        return audio
    fade_len = int(round(sample_rate * (fade_ms / 1000.0)))
    fade_len = max(0, min(fade_len, audio.size // 2))
    if fade_len == 0:
        return audio

    win = np.linspace(0.0, 1.0, fade_len, dtype=np.float32)
    audio[:fade_len] *= win
    audio[-fade_len:] *= win[::-1]
    return audio


def condition_audio(audio: np.ndarray, cfg: FSKConfig) -> np.ndarray:
    """Basic conditioning to reduce clipping/distortion.

    - remove DC
    - normalize to cfg.peak
    - apply gentle soft clipping
    - apply short fade-in/out
    """
    audio = audio.astype(np.float32, copy=False)
    audio = audio - float(audio.mean())

    max_abs = float(np.max(np.abs(audio))) if audio.size else 0.0
    if max_abs > 0:
        audio = audio * (cfg.peak / max_abs)

    if cfg.soft_clip_drive and cfg.soft_clip_drive > 0:
        drive = float(cfg.soft_clip_drive)
        # tanh soft clip normalized to keep peak roughly cfg.peak
        audio = np.tanh(drive * audio) / np.tanh(drive)

    audio = _apply_fade(audio, cfg.sample_rate, cfg.fade_ms)
    return audio.astype(np.float32, copy=False)


def modulate_bits(bits: np.ndarray, cfg: FSKConfig) -> np.ndarray:
    bits = np.asarray(bits, dtype=np.uint8)
    if bits.ndim != 1:
        raise ValueError("bits must be a 1D array")

    bit_samples = int(round(cfg.sample_rate * cfg.bit_duration))
    if bit_samples <= 0:
        raise ValueError("bit_duration too small for sample_rate")

    t = (np.arange(bit_samples, dtype=np.float32) / float(cfg.sample_rate)).astype(np.float32)

    out = np.empty(bits.size * bit_samples, dtype=np.float32)
    phase = 0.0

    idx = 0
    two_pi = float(2.0 * np.pi)
    for bit in bits:
        freq = cfg.f1 if int(bit) == 1 else cfg.f0
        seg = np.sin(phase + two_pi * float(freq) * t, dtype=np.float32)
        out[idx : idx + bit_samples] = seg
        phase = float((phase + two_pi * float(freq) * (bit_samples / float(cfg.sample_rate))) % two_pi)
        idx += bit_samples

    return condition_audio(out, cfg)


def modulate_packet_stream(packet_stream: bytes, cfg: Optional[FSKConfig] = None) -> np.ndarray:
    """FSK-modulate a packet byte-stream into audio samples (float32)."""
    cfg = cfg or FSKConfig()
    bits = bytes_to_bits(packet_stream)
    return modulate_bits(bits, cfg)
