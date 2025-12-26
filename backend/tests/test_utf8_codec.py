import os
import sys
import unittest


# Ensure backend/core is importable (matches app.py approach)
THIS_DIR = os.path.dirname(__file__)
CORE_DIR = os.path.abspath(os.path.join(THIS_DIR, "..", "core"))
if CORE_DIR not in sys.path:
    sys.path.append(CORE_DIR)

from sender import encode_text_to_bytes
from receiver import decode_bytes_to_text


class TestUtf8Codec(unittest.TestCase):
    def test_round_trip_messages(self):
        messages = [
            "Hello, world!",
            "",  # empty
            "Line1\nLine2\tTabbed",
            "नमस्ते",  # non-latin
            "Hello 👋🌍",  # emoji/surrogates handled by Python's unicode
        ]

        for message in messages:
            encoded = encode_text_to_bytes(message)
            self.assertIsInstance(encoded, (bytes, bytearray))
            self.assertEqual(encoded, message.encode("utf-8"))

            decoded = decode_bytes_to_text(encoded)
            self.assertEqual(decoded, message)

    def test_accepts_bytearray_and_memoryview(self):
        message = "bytearray/memoryview"
        encoded = encode_text_to_bytes(message)

        self.assertEqual(decode_bytes_to_text(bytearray(encoded)), message)
        self.assertEqual(decode_bytes_to_text(memoryview(encoded)), message)


if __name__ == "__main__":
    unittest.main()
