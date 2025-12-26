from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from packet_format import (
    Frame,
    FrameType,
    PAYLOAD_LEN_BYTES,
    scan_frames,
    sha256,
)

from .utf8_decoder import decode_bytes_to_text


@dataclass(slots=True)
class PartialMessage:
    message_id: int
    total_packets: Optional[int] = None
    total_message_len: Optional[int] = None
    expected_sha256: Optional[bytes] = None
    packets: Dict[int, bytes] = None

    def __post_init__(self) -> None:
        if self.packets is None:
            self.packets = {}


def _extract_payload(frame: Frame) -> bytes:
    plen = frame.header.payload_len
    return frame.payload[:plen]


def decode_stream_to_message_bytes(stream: bytes) -> list[bytes]:
    """Decode all complete messages (raw bytes) found in a stream.

    Output is the trimmed reassembled message bytes (before UTF-8 decoding).
    The stream may contain leading/trailing noise bytes.
    """
    found = scan_frames(stream)
    if not found:
        return []

    by_id: Dict[int, PartialMessage] = {}

    for _offset, frame in found:
        mid = frame.header.message_id
        pm = by_id.get(mid)
        if pm is None:
            pm = PartialMessage(message_id=mid)
            by_id[mid] = pm

        # Track totals if consistent
        if pm.total_packets is None:
            pm.total_packets = frame.header.total_packets
        if pm.total_message_len is None:
            pm.total_message_len = frame.header.total_message_len

        if frame.header.frame_type == int(FrameType.MSG_META):
            payload = _extract_payload(frame)
            if len(payload) >= 32:
                pm.expected_sha256 = payload[:32]

        elif frame.header.frame_type == int(FrameType.DATA):
            payload = _extract_payload(frame)
            pm.packets[frame.header.packet_index] = payload

        else:
            # END is currently ignored; totals already cover completeness.
            pass

    decoded_messages: list[bytes] = []

    for pm in by_id.values():
        if pm.total_packets is None or pm.total_message_len is None:
            continue
        if pm.total_packets <= 0:
            continue

        if len(pm.packets) < pm.total_packets:
            continue

        # Reassemble in order
        parts: list[bytes] = []
        missing = False
        for i in range(pm.total_packets):
            chunk = pm.packets.get(i)
            if chunk is None:
                missing = True
                break
            parts.append(chunk)
        if missing:
            continue

        message_bytes = b"".join(parts)
        message_bytes = message_bytes[: pm.total_message_len]

        if pm.expected_sha256 is not None:
            if sha256(message_bytes) != pm.expected_sha256:
                continue

        decoded_messages.append(message_bytes)

    return decoded_messages


def decode_stream_first_message_bytes(stream: bytes) -> Optional[bytes]:
    messages = decode_stream_to_message_bytes(stream)
    return messages[0] if messages else None


def decode_stream_to_messages(stream: bytes, *, encoding: str = "utf-8") -> list[str]:
    """Decode all complete messages found in a stream (as text)."""
    out: list[str] = []
    for message_bytes in decode_stream_to_message_bytes(stream):
        out.append(decode_bytes_to_text(message_bytes, encoding=encoding))
    return out


def decode_stream_first_message(stream: bytes, *, encoding: str = "utf-8") -> Optional[str]:
    """Decode the first complete message found in a stream (as text)."""
    message_bytes = decode_stream_first_message_bytes(stream)
    if message_bytes is None:
        return None
    return decode_bytes_to_text(message_bytes, encoding=encoding)
