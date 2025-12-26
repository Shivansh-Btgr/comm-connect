from __future__ import annotations

from typing import Union


ByteLike = Union[bytes, bytearray, memoryview]


def decode_bytes_to_text(data: ByteLike, *, encoding: str = "utf-8") -> str:
    """Decode a byte array into the original text message.

    Args:
        data: Bytes/bytearray/memoryview containing encoded text.
        encoding: Text encoding to use (defaults to UTF-8).

    Returns:
        Decoded text.

    Raises:
        TypeError: If data is not bytes-like.
        LookupError: If encoding is unknown.
        UnicodeDecodeError: If data cannot be decoded with encoding.
    """
    if isinstance(data, memoryview):
        data_bytes = data.tobytes()
    elif isinstance(data, (bytes, bytearray)):
        data_bytes = bytes(data)
    else:
        raise TypeError(
            f"data must be bytes-like (bytes|bytearray|memoryview), got {type(data).__name__}"
        )

    return data_bytes.decode(encoding)
