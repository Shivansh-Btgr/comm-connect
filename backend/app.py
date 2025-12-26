"""Flask Web Application for CommConnect.

Uses the new modular pipeline:
sender.utf8_encoder -> sender.packet_encoder -> sender.fsk_modulator -> sender.wav_writer
receiver.wav_reader -> receiver.fsk_demodulator -> receiver.packet_decoder -> receiver.utf8_decoder
"""

from __future__ import annotations

import json
import os
import traceback
import wave
from datetime import datetime
from tempfile import NamedTemporaryFile
from typing import Any, Dict, Optional

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.utils import safe_join

# Import from backend/core via sys.path (matches existing project convention)
import sys

CORE_DIR = os.path.join(os.path.dirname(__file__), "core")
if CORE_DIR not in sys.path:
    sys.path.append(CORE_DIR)

from sender import SenderPipelineConfig, message_to_wav
from receiver import ReceiverPipelineConfig, wav_to_message_text


app = Flask(__name__)

SENDER_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "sender output")
os.makedirs(SENDER_OUTPUT_DIR, exist_ok=True)


def _wav_info(path: str) -> Dict[str, Any]:
    with wave.open(path, "rb") as wf:
        frames = wf.getnframes()
        sr = wf.getframerate()
        duration = (frames / float(sr)) if sr else 0.0
        return {
            "sample_rate": int(sr),
            "samples": int(frames),
            "duration": float(duration),
            "channels": int(wf.getnchannels()),
            "sampwidth": int(wf.getsampwidth()),
        }


def _list_wavs() -> list[Dict[str, Any]]:
    items: list[Dict[str, Any]] = []
    for filename in os.listdir(SENDER_OUTPUT_DIR):
        if not filename.lower().endswith(".wav"):
            continue
        filepath = os.path.join(SENDER_OUTPUT_DIR, filename)
        try:
            stat = os.stat(filepath)
            items.append(
                {
                    "filename": filename,
                    "size": stat.st_size,
                    "created": datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
        except OSError:
            continue

    items.sort(key=lambda x: x["created"], reverse=True)
    return items


def _write_sidecar_metadata(wav_path: str, meta: Dict[str, Any]) -> None:
    sidecar = wav_path + ".json"
    try:
        with open(sidecar, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
    except OSError:
        # Sidecar is best-effort.
        pass


def _read_sidecar_metadata(wav_path: str) -> Optional[Dict[str, Any]]:
    sidecar = wav_path + ".json"
    try:
        with open(sidecar, "r", encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return None
    except json.JSONDecodeError:
        return None


@app.route('/')
def index():
    """Render the main page."""
    return render_template('index.html')


@app.route('/api/process-message', methods=['POST'])
def process_message():
    """
    Process a message and generate audio.
    
    Expected JSON:
    {
        "message": "Text message to transmit",
        "fec_symbols": 32,
        "bit_duration": 0.075,
        "inter_chunk_gap": 0.400
    }
    
    Returns JSON:
    {
        "success": true,
        "filename": "message_timestamp.wav",
        "duration": 2.5,
        "info": {...}
    }
    """
    try:
        data = request.get_json(force=True, silent=True) or {}
        message = (data.get("message") or "").strip()

        if not message:
            return jsonify({"success": False, "error": "Message cannot be empty"}), 400

        # UI sends these, but current pipeline only uses bit_duration.
        bit_duration = float(data.get("bit_duration", 0.008))
        fec_symbols = int(data.get("fec_symbols", 32))

        if fec_symbols != 32:
            return jsonify(
                {
                    "success": False,
                    "error": "This build currently uses fixed Reed–Solomon parity (32 symbols).",
                }
            ), 400

        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"message_{timestamp}.wav"

        cfg = SenderPipelineConfig(
            output_dir=SENDER_OUTPUT_DIR,
            # Keep sample rate stable for browser playback.
            sample_rate=44100,
            bit_duration=bit_duration,
            f0=1200.0,
            f1=2200.0,
            meta_repeats=3,
        )

        filepath = message_to_wav(message, cfg=cfg, filename=filename)
        info = _wav_info(filepath)

        _write_sidecar_metadata(
            filepath,
            {
                "bit_duration": cfg.bit_duration,
                "sample_rate": cfg.sample_rate,
                "f0": cfg.f0,
                "f1": cfg.f1,
                "meta_repeats": cfg.meta_repeats,
            },
        )

        return jsonify(
            {
                "success": True,
                "filename": filename,
                "duration": info["duration"],
                "info": {
                    "message_length": len(message),
                    "chunks": None,
                    "audio_duration": info["duration"],
                    "sample_rate": info["sample_rate"],
                    "total_samples": info["samples"],
                },
            }
        )

    except Exception as e:
        print(f"Error processing message: {str(e)}")
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/audio/<filename>')
def get_audio(filename):
    """Serve audio file."""
    try:
        filepath = safe_join(SENDER_OUTPUT_DIR, filename)
        if not filepath or not os.path.exists(filepath):
            return jsonify({"success": False, "error": "File not found"}), 404
        return send_file(filepath, mimetype="audio/wav")
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/messages')
def get_messages():
    """Get list of processed messages."""
    try:
        return jsonify({"success": True, "messages": _list_wavs()})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/receive-message/<filename>', methods=['POST'])
def receive_message(filename):
    """Decode an audio file from the sender output folder."""
    try:
        filepath = safe_join(SENDER_OUTPUT_DIR, filename)
        if not filepath or not os.path.exists(filepath):
            return jsonify({"success": False, "error": "Audio file not found"}), 404

        meta = _read_sidecar_metadata(filepath) or {}
        cfg = ReceiverPipelineConfig(
            bit_duration=float(meta.get("bit_duration", 0.008)),
            f0=float(meta.get("f0", 1200.0)),
            f1=float(meta.get("f1", 2200.0)),
        )

        message = wav_to_message_text(filepath, cfg=cfg)
        if message is None:
            return jsonify({"success": False, "error": "Decoding failed"}), 400

        return jsonify({"success": True, "message": message, "statistics": {}})

    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/receive-upload", methods=["POST"])
def receive_upload():
    """Decode an uploaded WAV file (e.g., recorded from microphone in browser)."""
    try:
        if "audio" not in request.files:
            return jsonify({"success": False, "error": "Missing 'audio' file"}), 400

        audio_file = request.files["audio"]
        if not audio_file.filename:
            return jsonify({"success": False, "error": "Empty filename"}), 400

        bit_duration = float(request.form.get("bit_duration", 0.008))
        f0 = float(request.form.get("f0", 1200.0))
        f1 = float(request.form.get("f1", 2200.0))

        cfg = ReceiverPipelineConfig(bit_duration=bit_duration, f0=f0, f1=f1)

        tmp = NamedTemporaryFile(suffix=".wav", delete=False)
        tmp_path = tmp.name
        tmp.close()

        try:
            audio_file.save(tmp_path)
            message = wav_to_message_text(tmp_path, cfg=cfg)
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

        if message is None:
            return jsonify({"success": False, "error": "Decoding failed"}), 400
        return jsonify({"success": True, "message": message})

    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


if __name__ == "__main__":
    # Dev server
    app.run(host="127.0.0.1", port=5000, debug=True)
