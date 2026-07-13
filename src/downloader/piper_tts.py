"""
Piper TTS Manager — Local neural text-to-speech narration engine.

Uses the Piper TTS executable (https://github.com/rhasspy/piper) with bundled ONNX
voice models to synthesise offline narration audio from product scripts.

Falls back gracefully to gTTS (online) → pyttsx3 (OS SAPI) → silent if Piper not found.
"""

import os
import json
import wave
import logging
import subprocess
import tempfile
import shutil

logger = logging.getLogger("AmazonPinterestBot")

# ---------------------------------------------------------------------------
# Piper binary / model discovery
# ---------------------------------------------------------------------------
def _find_piper() -> str:
    """Return path to the piper executable, or '' if not found."""
    candidates = [
        os.path.join(os.path.dirname(__file__), "..", "..", "piper", "piper.exe"),  # bundled Windows
        os.path.join(os.path.dirname(__file__), "..", "..", "piper", "piper"),       # bundled Linux/macOS
        shutil.which("piper") or "",
    ]
    for p in candidates:
        p = os.path.normpath(p) if p else ""
        if p and os.path.isfile(p):
            return p
    return ""


def _find_model(voice: str = "en_US-lessac-medium") -> str:
    """Return path to a .onnx model file, or '' if not found."""
    search_dirs = [
        os.path.join(os.path.dirname(__file__), "..", "..", "piper", "voices"),
        os.path.expanduser("~/.local/share/piper"),
        "/usr/share/piper",
    ]
    for d in search_dirs:
        candidate = os.path.join(d, f"{voice}.onnx")
        if os.path.isfile(candidate):
            return candidate
    return ""


# ---------------------------------------------------------------------------
# Duration helpers
# ---------------------------------------------------------------------------
def get_wav_duration(wav_path: str) -> float:
    """Return duration of a WAV file in seconds, or 0 on error."""
    try:
        with wave.open(wav_path, "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return frames / float(rate)
    except Exception as e:
        logger.warning(f"Could not read WAV duration: {e}")
        return 0.0


def estimate_script_duration(text: str, wpm: int = 140) -> float:
    """Estimate speech duration in seconds based on word count."""
    words = len(text.split())
    return max(3.0, (words / wpm) * 60)


# ---------------------------------------------------------------------------
# TTS Backends
# ---------------------------------------------------------------------------
def _tts_piper(text: str, output_path: str, voice: str, piper_bin: str, model_path: str) -> bool:
    """Generate audio via local Piper TTS binary."""
    try:
        json_path = model_path + ".json"
        if not os.path.isfile(json_path):
            logger.warning(f"Piper model JSON config not found: {json_path}")
            return False

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as tf:
            tf.write(text)
            txt_path = tf.name

        cmd = [
            piper_bin,
            "--model", model_path,
            "--output_file", output_path,
        ]
        with open(txt_path, "r", encoding="utf-8") as stdin_file:
            result = subprocess.run(cmd, stdin=stdin_file,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        os.unlink(txt_path)

        if result.returncode == 0 and os.path.isfile(output_path):
            dur = get_wav_duration(output_path)
            logger.info(f"[Piper TTS] Generated {output_path} ({dur:.1f}s)")
            return True
        else:
            logger.warning(f"[Piper TTS] Failed: {result.stderr.decode(errors='ignore')[-500:]}")
            return False
    except Exception as e:
        logger.error(f"[Piper TTS] Exception: {e}")
        return False


def _tts_gtts(text: str, output_path: str) -> bool:
    """Online fallback using gTTS → MP3 → WAV via ffmpeg."""
    try:
        from gtts import gTTS
        mp3_path = output_path.replace(".wav", "_tmp.mp3")
        gTTS(text=text[:5000], lang="en").save(mp3_path)
        # Convert to WAV
        subprocess.run(
            ["ffmpeg", "-y", "-i", mp3_path, output_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        if os.path.isfile(output_path):
            os.unlink(mp3_path)
            logger.info(f"[gTTS fallback] Generated {output_path}")
            return True
    except Exception as e:
        logger.warning(f"[gTTS fallback] Failed: {e}")
    return False


def _tts_pyttsx3(text: str, output_path: str) -> bool:
    """Offline OS SAPI fallback using pyttsx3."""
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", 160)
        voices = engine.getProperty("voices")
        # Prefer a female voice
        for v in voices:
            if "female" in v.name.lower() or "zira" in v.name.lower():
                engine.setProperty("voice", v.id)
                break
        engine.save_to_file(text, output_path)
        engine.runAndWait()
        if os.path.isfile(output_path):
            logger.info(f"[pyttsx3 fallback] Generated {output_path}")
            return True
    except Exception as e:
        logger.warning(f"[pyttsx3 fallback] Failed: {e}")
    return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def generate_narration(
    script_text: str,
    output_path: str,
    voice: str = "en_US-lessac-medium",
    fallback_order: list = None,
) -> dict:
    """
    Generate voice narration audio from ``script_text`` and save to ``output_path`` (WAV).

    Returns a dict with:
        - ``success`` (bool)
        - ``engine`` (str)  — which TTS engine was used
        - ``duration`` (float) — audio length in seconds
        - ``output_path`` (str)
    """
    if fallback_order is None:
        fallback_order = ["piper", "gtts", "pyttsx3"]

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    result = {"success": False, "engine": "none", "duration": 0.0, "output_path": output_path}

    for engine in fallback_order:
        if engine == "piper":
            piper_bin = _find_piper()
            model_path = _find_model(voice)
            if piper_bin and model_path:
                ok = _tts_piper(script_text, output_path, voice, piper_bin, model_path)
                if ok:
                    result.update({"success": True, "engine": "piper",
                                   "duration": get_wav_duration(output_path)})
                    return result
            else:
                logger.info("[Piper TTS] Not found locally — skipping.")

        elif engine == "gtts":
            ok = _tts_gtts(script_text, output_path)
            if ok:
                result.update({"success": True, "engine": "gtts",
                               "duration": get_wav_duration(output_path)})
                return result

        elif engine == "pyttsx3":
            ok = _tts_pyttsx3(script_text, output_path)
            if ok:
                result.update({"success": True, "engine": "pyttsx3",
                               "duration": get_wav_duration(output_path)})
                return result

    logger.error("[TTS] All TTS engines failed. No narration generated.")
    result["duration"] = estimate_script_duration(script_text)
    return result


def list_available_voices(piper_voices_dir: str = None) -> list[dict]:
    """
    Return a list of locally available Piper voice models.
    Each entry: {'name': str, 'path': str, 'lang': str}
    """
    search_dirs = []
    if piper_voices_dir:
        search_dirs.append(piper_voices_dir)
    search_dirs += [
        os.path.join(os.path.dirname(__file__), "..", "..", "piper", "voices"),
        os.path.expanduser("~/.local/share/piper"),
    ]
    voices = []
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for fname in os.listdir(d):
            if fname.endswith(".onnx"):
                name = fname[:-5]
                lang = name.split("-")[0] if "-" in name else "en"
                voices.append({"name": name, "path": os.path.join(d, fname), "lang": lang})
    return voices
