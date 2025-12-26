from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import numpy as np

from .fsk_modulator import FSKConfig, modulate_packet_stream
from .packet_encoder import encode_bytes_to_stream
from .utf8_encoder import encode_text_to_bytes
from .wav_writer import write_wav_mono_16bit


@dataclass(frozen=True, slots=True)
class SenderPipelineConfig:
    output_dir: str
    sample_rate: int = 8000
    bit_duration: float = 0.008
    f0: float = 1200.0
    f1: float = 2200.0
    meta_repeats: int = 3


def message_to_wav(
    message: str,
    *,
    cfg: Optional[SenderPipelineConfig] = None,
    filename: Optional[str] = None,
) -> str:
    """End-to-end sender pipeline:

    1) UTF-8 encode message -> bytes
    2) Packetize + add CRC + RS FEC -> packet byte stream
    3) FSK modulate + condition -> float32 audio
    4) Write 16-bit PCM WAV into "sender output" folder

    Returns:
        Path to the written WAV file.
    """
    if cfg is None:
        # Default output folder: backend/sender output
        backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        cfg = SenderPipelineConfig(output_dir=os.path.join(backend_dir, "sender output"))

    os.makedirs(cfg.output_dir, exist_ok=True)

    msg_bytes = encode_text_to_bytes(message)
    packet_stream = encode_bytes_to_stream(msg_bytes, meta_repeats=cfg.meta_repeats)

    fsk_cfg = FSKConfig(
        sample_rate=cfg.sample_rate,
        bit_duration=cfg.bit_duration,
        f0=cfg.f0,
        f1=cfg.f1,
    )
    audio = modulate_packet_stream(packet_stream, fsk_cfg)

    if filename is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"message_{ts}.wav"

    out_path = os.path.join(cfg.output_dir, filename)
    write_wav_mono_16bit(out_path, audio, cfg.sample_rate)
    return out_path
