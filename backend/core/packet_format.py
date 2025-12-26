from __future__ import annotations

import hashlib
import struct
import zlib
from dataclasses import dataclass
from enum import IntEnum
from typing import Final, Iterable, Optional

from reedsolo import RSCodec, ReedSolomonError


PREAMBLE_BYTE: Final[int] = 0x55
PREAMBLE_LEN_BYTES: Final[int] = 64  # 64 bytes = 512 bits of 101010...

SFD: Final[bytes] = b"\xD3\x91\xD3\x91"  # Start Frame Delimiter (sync word)
SFD_LEN_BYTES: Final[int] = 4

VERSION: Final[int] = 1


class FrameType(IntEnum):
    MSG_META = 0x01
    DATA = 0x02
    END = 0x03


class Flags(IntEnum):
    FEC_NONE = 0x00


# Header is fixed-size (24 bytes) and big-endian.
# Fields:
#   version (u8)
#   frame_type (u8)
#   flags (u8)
#   header_len (u8)
#   message_id (u32)
#   packet_index (u16)
#   total_packets (u16)
#   payload_len (u16)
#   total_message_len (u32)
#   reserved (u32)
#   reserved2 (u16)
HEADER_FMT: Final[str] = ">BBBBIHHHIIH"
HEADER_LEN_BYTES: Final[int] = struct.calcsize(HEADER_FMT)  # 24

PAYLOAD_LEN_BYTES: Final[int] = 256
CRC_LEN_BYTES: Final[int] = 4

# Reed-Solomon FEC.
# reedsolo uses GF(256) with max codeword length 255 bytes.
# Our protected block is larger than 255, so we split into fixed-size data shards.
RS_NSYM: Final[int] = 32
RS_K: Final[int] = 223  # RS(255,223) => 32 parity
RS_N: Final[int] = RS_K + RS_NSYM  # 255
_RSC: Final[RSCodec] = RSCodec(RS_NSYM)

PROTECTED_BLOCK_LEN_BYTES: Final[int] = HEADER_LEN_BYTES + PAYLOAD_LEN_BYTES + CRC_LEN_BYTES
RS_SHARDS: Final[int] = (PROTECTED_BLOCK_LEN_BYTES + RS_K - 1) // RS_K
ENCODED_BLOCK_LEN_BYTES: Final[int] = RS_SHARDS * RS_N

FRAME_LEN_BYTES: Final[int] = PREAMBLE_LEN_BYTES + SFD_LEN_BYTES + ENCODED_BLOCK_LEN_BYTES


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


@dataclass(frozen=True, slots=True)
class FrameHeader:
    version: int
    frame_type: int
    flags: int
    header_len: int
    message_id: int
    packet_index: int
    total_packets: int
    payload_len: int
    total_message_len: int
    reserved: int = 0
    reserved2: int = 0

    def pack(self) -> bytes:
        if self.header_len != HEADER_LEN_BYTES:
            raise ValueError(f"header_len must be {HEADER_LEN_BYTES}, got {self.header_len}")
        return struct.pack(
            HEADER_FMT,
            self.version,
            self.frame_type,
            self.flags,
            self.header_len,
            self.message_id,
            self.packet_index,
            self.total_packets,
            self.payload_len,
            self.total_message_len,
            self.reserved,
            self.reserved2,
        )

    @staticmethod
    def unpack(data: bytes) -> "FrameHeader":
        if len(data) != HEADER_LEN_BYTES:
            raise ValueError(f"header must be {HEADER_LEN_BYTES} bytes, got {len(data)}")
        (
            version,
            frame_type,
            flags,
            header_len,
            message_id,
            packet_index,
            total_packets,
            payload_len,
            total_message_len,
            reserved,
            reserved2,
        ) = struct.unpack(HEADER_FMT, data)
        return FrameHeader(
            version=version,
            frame_type=frame_type,
            flags=flags,
            header_len=header_len,
            message_id=message_id,
            packet_index=packet_index,
            total_packets=total_packets,
            payload_len=payload_len,
            total_message_len=total_message_len,
            reserved=reserved,
            reserved2=reserved2,
        )


@dataclass(frozen=True, slots=True)
class Frame:
    header: FrameHeader
    payload: bytes  # always PAYLOAD_LEN_BYTES bytes (padded)

    def pack_protected_block(self) -> bytes:
        if len(self.payload) != PAYLOAD_LEN_BYTES:
            raise ValueError(f"payload must be {PAYLOAD_LEN_BYTES} bytes, got {len(self.payload)}")

        header_bytes = self.header.pack()
        protected_wo_crc = header_bytes + self.payload
        crc = crc32(protected_wo_crc)
        return protected_wo_crc + struct.pack(">I", crc)

    def pack_frame_bytes(self) -> bytes:
        preamble = bytes([PREAMBLE_BYTE]) * PREAMBLE_LEN_BYTES
        protected = self.pack_protected_block()
        encoded = rs_encode_protected_block(protected)
        return preamble + SFD + encoded


def rs_encode_protected_block(protected_block: bytes) -> bytes:
    if len(protected_block) != PROTECTED_BLOCK_LEN_BYTES:
        raise ValueError(
            f"protected_block must be {PROTECTED_BLOCK_LEN_BYTES} bytes, got {len(protected_block)}"
        )

    out = bytearray()
    for shard_index in range(RS_SHARDS):
        start = shard_index * RS_K
        end = min(start + RS_K, len(protected_block))
        shard = protected_block[start:end]
        if len(shard) < RS_K:
            shard = shard + (b"\x00" * (RS_K - len(shard)))
        codeword = _RSC.encode(shard)
        out.extend(codeword)
    return bytes(out)


def rs_decode_protected_block(encoded_block: bytes) -> Optional[bytes]:
    if len(encoded_block) != ENCODED_BLOCK_LEN_BYTES:
        return None

    recovered = bytearray()
    for shard_index in range(RS_SHARDS):
        start = shard_index * RS_N
        end = start + RS_N
        codeword = encoded_block[start:end]
        try:
            decoded, _ecc, _err = _RSC.decode(codeword)
        except ReedSolomonError:
            return None

        recovered.extend(bytes(decoded))

    return bytes(recovered[:PROTECTED_BLOCK_LEN_BYTES])


def build_payload(data: bytes, payload_len: int) -> bytes:
    if payload_len < 0 or payload_len > PAYLOAD_LEN_BYTES:
        raise ValueError(f"payload_len must be 0..{PAYLOAD_LEN_BYTES}, got {payload_len}")
    if len(data) != payload_len:
        raise ValueError(f"data length {len(data)} must equal payload_len {payload_len}")
    return data + (b"\x00" * (PAYLOAD_LEN_BYTES - payload_len))


def parse_frame_at(stream: bytes, frame_start: int) -> Optional[Frame]:
    """Parse a frame at an exact offset. Returns Frame if valid, else None."""
    frame_end = frame_start + FRAME_LEN_BYTES
    if frame_end > len(stream):
        return None

    preamble = stream[frame_start : frame_start + PREAMBLE_LEN_BYTES]
    if preamble != bytes([PREAMBLE_BYTE]) * PREAMBLE_LEN_BYTES:
        return None

    sfd_start = frame_start + PREAMBLE_LEN_BYTES
    if stream[sfd_start : sfd_start + SFD_LEN_BYTES] != SFD:
        return None

    encoded_start = sfd_start + SFD_LEN_BYTES
    encoded_end = encoded_start + ENCODED_BLOCK_LEN_BYTES
    encoded_block = stream[encoded_start:encoded_end]

    protected = rs_decode_protected_block(encoded_block)
    if protected is None:
        return None

    header_bytes = protected[:HEADER_LEN_BYTES]
    payload = protected[HEADER_LEN_BYTES : HEADER_LEN_BYTES + PAYLOAD_LEN_BYTES]
    crc_bytes = protected[-CRC_LEN_BYTES:]

    header = FrameHeader.unpack(header_bytes)
    if header.version != VERSION:
        return None
    if header.header_len != HEADER_LEN_BYTES:
        return None
    if header.payload_len > PAYLOAD_LEN_BYTES:
        return None

    expected_crc = struct.unpack(">I", crc_bytes)[0]
    actual_crc = crc32(header_bytes + payload)
    if expected_crc != actual_crc:
        return None

    return Frame(header=header, payload=payload)


def scan_frames(stream: bytes) -> list[tuple[int, Frame]]:
    """Scan a byte stream for valid frames; returns (offset, frame) list."""
    results: list[tuple[int, Frame]] = []
    if len(stream) < FRAME_LEN_BYTES:
        return results

    # Search by SFD occurrences, then validate preamble + CRC.
    start = 0
    while True:
        sfd_pos = stream.find(SFD, start)
        if sfd_pos == -1:
            break

        frame_start = sfd_pos - PREAMBLE_LEN_BYTES
        if frame_start >= 0:
            frame = parse_frame_at(stream, frame_start)
            if frame is not None:
                results.append((frame_start, frame))
                start = frame_start + FRAME_LEN_BYTES
                continue

        start = sfd_pos + 1

    return results


def frames_to_stream(frames: Iterable[Frame]) -> bytes:
    return b"".join(frame.pack_frame_bytes() for frame in frames)
