import os
import sys
import unittest


# Ensure backend/core is importable (matches app.py approach)
THIS_DIR = os.path.dirname(__file__)
CORE_DIR = os.path.abspath(os.path.join(THIS_DIR, "..", "core"))
if CORE_DIR not in sys.path:
    sys.path.append(CORE_DIR)

from sender import encode_message_to_stream
from receiver import decode_stream_first_message, decode_stream_to_messages


class TestPacketFraming(unittest.TestCase):
    def test_round_trip_with_leading_noise(self):
        message = "Hello from noisy recording 👋"
        stream = encode_message_to_stream(message, meta_repeats=3)

        noisy = b"NOISE" * 200 + stream + b"TAIL" * 50
        decoded = decode_stream_first_message(noisy)

        self.assertEqual(decoded, message)

    def test_round_trip_empty_message(self):
        message = ""
        stream = encode_message_to_stream(message)
        decoded = decode_stream_first_message(b"\x00\x01\x02" + stream)
        self.assertEqual(decoded, message)

    def test_multiple_messages_in_one_stream(self):
        m1 = "First"
        m2 = "Second message"

        stream = (
            b"\x99" * 123
            + encode_message_to_stream(m1, meta_repeats=2)
            + b"\x77" * 10
            + encode_message_to_stream(m2, meta_repeats=2)
        )

        decoded_all = decode_stream_to_messages(stream)
        self.assertIn(m1, decoded_all)
        self.assertIn(m2, decoded_all)


if __name__ == "__main__":
    unittest.main()
