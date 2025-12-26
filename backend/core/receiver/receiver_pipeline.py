from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .packet_decoder import decode_stream_first_message_bytes
from .utf8_decoder import decode_bytes_to_text
from .wav_packet_decoder import decode_wav_to_packet_stream
from .fsk_demodulator import FSKConfig


@dataclass(frozen=True, slots=True)
class ReceiverPipelineConfig:
    bit_duration: float = 0.008
    f0: float = 1200.0
    f1: float = 2200.0


def wav_to_message_bytes(wav_path: str, *, cfg: Optional[ReceiverPipelineConfig] = None) -> Optional[bytes]:
    """End-to-end receiver pipeline returning raw message bytes.

    1) Read WAV and demodulate FSK -> packet byte stream
    2) Packet decoder reassembles -> original message bytes (trimmed)
    """
    cfg = cfg or ReceiverPipelineConfig()

    fsk_cfg = FSKConfig(sample_rate=0, bit_duration=cfg.bit_duration, f0=cfg.f0, f1=cfg.f1)
    packet_stream, _best_offset, _sr = decode_wav_to_packet_stream(wav_path, fsk_cfg)
    return decode_stream_first_message_bytes(packet_stream)


def wav_to_message_text(
    wav_path: str,
    *,
    cfg: Optional[ReceiverPipelineConfig] = None,
    encoding: str = "utf-8",
) -> Optional[str]:
    """End-to-end receiver pipeline returning decoded text.

    1) WAV -> packet stream
    2) Packet stream -> original message bytes
    3) UTF-8 decode -> message text
    """
    message_bytes = wav_to_message_bytes(wav_path, cfg=cfg)
    if message_bytes is None:
        return None
    return decode_bytes_to_text(message_bytes, encoding=encoding)
