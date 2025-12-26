from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from packet_format import SFD, scan_frames


@dataclass(frozen=True, slots=True)
class FSKConfig:
    sample_rate: int = 44100
    bit_duration: float = 0.01
    f0: float = 1200.0
    f1: float = 2200.0


def _bit_samples(cfg: FSKConfig) -> int:
    n = int(round(cfg.sample_rate * cfg.bit_duration))
    if n <= 0:
        raise ValueError("bit_duration too small for sample_rate")
    return n


def _demodulate_bits_at_offset(audio: np.ndarray, cfg: FSKConfig, offset: int) -> np.ndarray:
    n = _bit_samples(cfg)
    if offset < 0 or offset >= n:
        raise ValueError("offset out of range")

    x = np.asarray(audio, dtype=np.float32)
    x = x - float(x.mean())

    usable = (x.size - offset) // n
    if usable <= 0:
        return np.zeros((0,), dtype=np.uint8)

    trimmed = x[offset : offset + usable * n]
    windows = trimmed.reshape(usable, n)

    t = (np.arange(n, dtype=np.float32) / float(cfg.sample_rate)).astype(np.float32)
    w0_sin = np.sin(2.0 * np.pi * float(cfg.f0) * t, dtype=np.float32)
    w0_cos = np.cos(2.0 * np.pi * float(cfg.f0) * t, dtype=np.float32)
    w1_sin = np.sin(2.0 * np.pi * float(cfg.f1) * t, dtype=np.float32)
    w1_cos = np.cos(2.0 * np.pi * float(cfg.f1) * t, dtype=np.float32)

    i0 = windows @ w0_cos
    q0 = windows @ w0_sin
    i1 = windows @ w1_cos
    q1 = windows @ w1_sin

    p0 = i0 * i0 + q0 * q0
    p1 = i1 * i1 + q1 * q1

    return (p1 > p0).astype(np.uint8)


def bits_to_bytes(bits: np.ndarray) -> bytes:
    bits = np.asarray(bits, dtype=np.uint8)
    if bits.size < 8:
        return b""
    usable = (bits.size // 8) * 8
    b = np.packbits(bits[:usable], bitorder="big")
    return bytes(b.tobytes())


def demodulate_audio_to_packet_stream(
    audio: np.ndarray,
    cfg: Optional[FSKConfig] = None,
    *,
    offset_search: bool = True,
) -> Tuple[bytes, int]:
    """Demodulate audio into a byte stream and pick best bit alignment.

    Returns:
        (byte_stream, best_offset)

    Strategy:
        - Try candidate sample offsets within one bit window.
        - Convert bits->bytes for each candidate.
        - Choose offset that yields the most valid frames via packet_format.scan_frames.

    This handles recordings with leading noise (unknown start time) as long as the
    sample_rate and bit_duration match the transmitter.
    """
    cfg = cfg or FSKConfig()
    n = _bit_samples(cfg)

    if not offset_search:
        bits = _demodulate_bits_at_offset(audio, cfg, 0)
        return bits_to_bytes(bits), 0

    # Coarse-to-fine search to keep runtime reasonable.
    coarse_step = max(1, n // 16)
    coarse_offsets = list(range(0, n, coarse_step))

    best = (0, -1, None)  # (frames_found, -earliest_start, offset)

    def score_offset(off: int) -> tuple[int, int, int]:
        bits = _demodulate_bits_at_offset(audio, cfg, off)
        data = bits_to_bytes(bits)
        frames = scan_frames(data)
        if not frames:
            # Secondary heuristic: count SFD occurrences (cheap proxy for alignment)
            sfd_count = data.count(SFD)
            return 0, sfd_count, 0
        earliest = min(pos for pos, _f in frames)
        return len(frames), data.count(SFD), -earliest

    for off in coarse_offsets:
        frames_found, sfd_count, neg_earliest = score_offset(off)
        cand = (frames_found, sfd_count, neg_earliest, off)
        if cand > best:
            best = cand

    # Refine around best coarse offset
    best_off = int(best[3]) if len(best) > 3 and best[3] is not None else 0
    start = max(0, best_off - coarse_step)
    end = min(n - 1, best_off + coarse_step)

    for off in range(start, end + 1):
        frames_found, sfd_count, neg_earliest = score_offset(off)
        cand = (frames_found, sfd_count, neg_earliest, off)
        if cand > best:
            best = cand

    best_off = int(best[3]) if len(best) > 3 and best[3] is not None else 0
    bits = _demodulate_bits_at_offset(audio, cfg, best_off)
    return bits_to_bytes(bits), best_off
