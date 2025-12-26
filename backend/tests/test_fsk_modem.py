import os
import sys
import tempfile
import unittest

import numpy as np


# Ensure backend/core is importable (matches app.py approach)
THIS_DIR = os.path.dirname(__file__)
CORE_DIR = os.path.abspath(os.path.join(THIS_DIR, "..", "core"))
if CORE_DIR not in sys.path:
    sys.path.append(CORE_DIR)

from receiver import FSKDemodConfig, decode_stream_first_message, demodulate_audio_to_packet_stream
from receiver import decode_wav_to_packet_stream
from sender import FSKModConfig, encode_message_to_stream, modulate_packet_stream, write_wav_mono_16bit


class TestFskModem(unittest.TestCase):
    def test_fsk_round_trip_packets_and_message(self):
        message = "FSK round-trip ✅"

        packet_stream = encode_message_to_stream(message, meta_repeats=1)

        cfg_tx = FSKModConfig(sample_rate=44100, bit_duration=0.0025, f0=1200.0, f1=2200.0)
        audio = modulate_packet_stream(packet_stream, cfg_tx)

        # Add leading noise with a non-bit-aligned length to force offset search.
        rng = np.random.default_rng(123)
        lead_noise = (rng.standard_normal(137).astype(np.float32) * 0.05)
        tail_noise = (rng.standard_normal(211).astype(np.float32) * 0.05)
        recorded = np.concatenate([lead_noise, audio, tail_noise]).astype(np.float32)

        cfg_rx = FSKDemodConfig(sample_rate=cfg_tx.sample_rate, bit_duration=cfg_tx.bit_duration, f0=cfg_tx.f0, f1=cfg_tx.f1)
        recovered_stream, best_offset = demodulate_audio_to_packet_stream(recorded, cfg_rx)

        decoded = decode_stream_first_message(recovered_stream)
        self.assertEqual(decoded, message)

        # Sanity: alignment search actually did work (offset can be 0, but should be valid int)
        self.assertIsInstance(best_offset, int)

    def test_fsk_round_trip_through_wav_file(self):
        message = "WAV round-trip over FSK"

        packet_stream = encode_message_to_stream(message, meta_repeats=1)

        # Use a lower sample rate with more samples/bit for robustness after 16-bit WAV quantization.
        cfg_tx = FSKModConfig(sample_rate=8000, bit_duration=0.008, f0=1200.0, f1=2200.0)
        audio = modulate_packet_stream(packet_stream, cfg_tx)

        rng = np.random.default_rng(7)
        lead_noise = (rng.standard_normal(503).astype(np.float32) * 0.01)
        tail_noise = (rng.standard_normal(271).astype(np.float32) * 0.01)
        recorded = np.concatenate([lead_noise, audio, tail_noise]).astype(np.float32)

        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp.close()
        try:
            write_wav_mono_16bit(tmp.name, recorded, cfg_tx.sample_rate)

            cfg_rx = FSKDemodConfig(
                sample_rate=cfg_tx.sample_rate,
                bit_duration=cfg_tx.bit_duration,
                f0=cfg_tx.f0,
                f1=cfg_tx.f1,
            )
            recovered_stream, best_offset, _sr = decode_wav_to_packet_stream(tmp.name, cfg_rx)

            decoded = decode_stream_first_message(recovered_stream)
            self.assertEqual(decoded, message)
            self.assertIsInstance(best_offset, int)
        finally:
            try:
                os.remove(tmp.name)
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()
