from __future__ import annotations

import secrets
from typing import Optional

from packet_format import (
    Flags,
    Frame,
    FrameHeader,
    FrameType,
    HEADER_LEN_BYTES,
    PAYLOAD_LEN_BYTES,
    VERSION,
    build_payload,
    frames_to_stream,
    sha256,
)

from .utf8_encoder import encode_text_to_bytes


def _generate_message_id() -> int:
    # 32-bit message ID; good enough for demo purposes.
    return secrets.randbits(32)


def packetize_message_bytes(message_bytes: bytes) -> list[bytes]:
    if not isinstance(message_bytes, (bytes, bytearray, memoryview)):
        raise TypeError("message_bytes must be bytes-like")

    message_bytes = bytes(message_bytes)
    if len(message_bytes) == 0:
        return [b""]

    chunks: list[bytes] = []
    for i in range(0, len(message_bytes), PAYLOAD_LEN_BYTES):
        chunks.append(message_bytes[i : i + PAYLOAD_LEN_BYTES])
    return chunks


def encode_bytes_to_frames(
    message_bytes: bytes,
    *,
    message_id: Optional[int] = None,
    meta_repeats: int = 3,
) -> list[Frame]:
    if meta_repeats < 1:
        raise ValueError("meta_repeats must be >= 1")

    msg_id = _generate_message_id() if message_id is None else int(message_id) & 0xFFFFFFFF
    message_bytes = bytes(message_bytes)

    chunks = packetize_message_bytes(message_bytes)
    total_packets = len(chunks)
    total_message_len = len(message_bytes)
    digest = sha256(message_bytes)

    meta = build_meta_frame(
        message_id=msg_id,
        total_packets=total_packets,
        total_message_len=total_message_len,
        message_sha256=digest,
    )
    data_frames = build_data_frames(message_id=msg_id, message_bytes=message_bytes)
    return ([meta] * meta_repeats) + data_frames


def encode_bytes_to_stream(
    message_bytes: bytes,
    *,
    message_id: Optional[int] = None,
    meta_repeats: int = 3,
) -> bytes:
    frames = encode_bytes_to_frames(message_bytes, message_id=message_id, meta_repeats=meta_repeats)
    return frames_to_stream(frames)


def build_meta_frame(
    *,
    message_id: int,
    total_packets: int,
    total_message_len: int,
    message_sha256: bytes,
) -> Frame:
    if len(message_sha256) != 32:
        raise ValueError("message_sha256 must be 32 bytes")

    payload_len = 32
    payload = build_payload(message_sha256, payload_len)

    header = FrameHeader(
        version=VERSION,
        frame_type=int(FrameType.MSG_META),
        flags=int(Flags.FEC_NONE),
        header_len=HEADER_LEN_BYTES,
        message_id=message_id,
        packet_index=0,
        total_packets=total_packets,
        payload_len=payload_len,
        total_message_len=total_message_len,
    )
    return Frame(header=header, payload=payload)


def build_data_frames(*, message_id: int, message_bytes: bytes) -> list[Frame]:
    chunks = packetize_message_bytes(message_bytes)
    total_packets = len(chunks)
    total_message_len = len(message_bytes)

    frames: list[Frame] = []
    for packet_index, chunk in enumerate(chunks):
        payload_len = len(chunk)
        payload = build_payload(chunk, payload_len)

        header = FrameHeader(
            version=VERSION,
            frame_type=int(FrameType.DATA),
            flags=int(Flags.FEC_NONE),
            header_len=HEADER_LEN_BYTES,
            message_id=message_id,
            packet_index=packet_index,
            total_packets=total_packets,
            payload_len=payload_len,
            total_message_len=total_message_len,
        )
        frames.append(Frame(header=header, payload=payload))

    return frames


def encode_message_to_frames(
    message: str,
    *,
    message_id: Optional[int] = None,
    meta_repeats: int = 3,
    encoding: str = "utf-8",
) -> list[Frame]:
    if not isinstance(message, str):
        raise TypeError("message must be str")

    message_bytes = encode_text_to_bytes(message, encoding=encoding)
    return encode_bytes_to_frames(message_bytes, message_id=message_id, meta_repeats=meta_repeats)


def encode_message_to_stream(
    message: str,
    *,
    message_id: Optional[int] = None,
    meta_repeats: int = 3,
    encoding: str = "utf-8",
) -> bytes:
    frames = encode_message_to_frames(
        message,
        message_id=message_id,
        meta_repeats=meta_repeats,
        encoding=encoding,
    )
    return frames_to_stream(frames)
