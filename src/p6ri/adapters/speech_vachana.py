"""SpeechPort with VachanaTTS. Runs only in the voice environment, never in the request path.

Third-party packages are imported when used, so that the application stays stdlib-only.
"""

from __future__ import annotations

import io
import os
import subprocess
import tempfile
import wave
from pathlib import Path

from p6ri.adapters.speech_text import (Unspeakable, clip_name, negation_kept, speech_parts,
                                       speech_text)

RATE = 24_000
LOUDNESS = "loudnorm=I=-16:TP=-1.5:LRA=11"  # clear on a phone speaker
SPEECH_LEVEL = 0.08  # strength of the synthetic voice before loudness filtering
_SOURCE = "https://huggingface.co/VIZINTZOR/VachanaTTS/resolve/main"


def recording(folder: Path, name: str, level: float = SPEECH_LEVEL):
    """An approved sound for letter names: silence trimmed, loudness matched. None if absent."""
    import numpy

    found = sorted(Path(folder).glob(f"{name}.*"))
    if not found:
        return None
    trim = "silenceremove=start_periods=1:start_threshold=-45dB,areverse"
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(found[0]), "-af", f"{trim},{trim}",
                          "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"],
                         capture_output=True, check=True).stdout
    audio = numpy.frombuffer(raw, dtype=numpy.float32)
    if not len(audio):
        raise ValueError(f"{found[0].name}: no sound in the recording")
    strength = float(numpy.sqrt(numpy.mean(audio**2)))
    return numpy.clip(audio * (level / max(strength, 1e-6)), -0.99, 0.99)


class VachanaSpeech:
    def __init__(self, voice: str, models: Path, clips: Path) -> None:
        self.voice, self.models, self.clips = voice, Path(models), Path(clips)
        self._loaded: dict = {}
        os.environ.setdefault("PYTHAINLP_OFFLINE", "1")

    def waveform(self, text: str, voice: str = ""):
        import numpy
        import soundfile
        from vachanatts.main import download_voice
        from vachanatts.voice import Voice

        voice = voice or self.voice
        if voice not in self._loaded:
            self._loaded[voice] = Voice.load(
                download_voice(f"{_SOURCE}/voices/{voice}.onnx", str(self.models / f"{voice}.onnx")),
                download_voice(f"{_SOURCE}/speaker_config.json",
                               str(self.models / "speaker_config.json")))
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as target:
            self._loaded[voice].synthesize_wav(text, target)
        buffer.seek(0)
        audio, rate = soundfile.read(buffer, dtype="float32")
        times = numpy.arange(0, len(audio), rate / RATE)
        return numpy.interp(times, numpy.arange(len(audio)), audio).astype("float32")

    def sounds(self, text: str) -> str:
        from vachanatts.th_phonemizer import phonemizer

        return " ".join("".join(sentence) for sentence in phonemizer(text))

    def synthesize(self, text: str, target: Path) -> int:
        """Write an m4a of exactly this text and return its length in milliseconds.

        Raises Unspeakable instead of producing audio that could change the meaning.
        """
        import numpy
        import soundfile

        spoken = speech_text(text)
        if not negation_kept(spoken, self.sounds(spoken)):
            raise Unspeakable("a negation would be pronounced wrongly")
        pieces = []
        for part in speech_parts(text):
            audio = recording(self.clips, clip_name(part)) if part.letters else None
            if part.letters and audio is None:
                raise Unspeakable(f"no approved sound for the letters {clip_name(part)}")
            pieces += [self.waveform(part.text) if audio is None else audio,
                       numpy.zeros(int(RATE * part.pause), dtype="float32")]
        samples = numpy.concatenate(pieces[:-1])
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "a.wav"
            soundfile.write(source, samples, RATE)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-af", LOUDNESS,
                            "-ar", str(RATE), "-c:a", "aac", "-b:a", "64k", str(target)], check=True)
        return round(len(samples) / RATE * 1000)
