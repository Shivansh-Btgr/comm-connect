from __future__ import annotations

from typing import Union


ByteLike = Union[bytes, bytearray, memoryview]


def encode_text_to_bytes(message: str, *, encoding: str = "utf-8") -> bytes:
    """Encode a text message into a UTF-encoded byte array.

    Args:
        message: Input text.
        encoding: Text encoding to use (defaults to UTF-8).

    Returns:
        UTF-encoded bytes.

    Raises:
        TypeError: If message is not a str.
        LookupError: If encoding is unknown.
        UnicodeEncodeError: If message cannot be encoded with encoding.
    """
    if not isinstance(message, str):
        raise TypeError(f"message must be str, got {type(message).__name__}")

    return message.encode(encoding)
