"""Voice trial (docs/design/VOICE.md section 9) with local open Thai voices.

The text is prepared by speech_text.py; the library's own number reading is not trusted.
Run with the separate environment:  .venv-voice/Scripts/python.exe scripts/voice_trial.py
Writes data/voice/out/ (ignored by Git): m4a files LINE can play, and results.json with
the text actually sent to each voice. All sentences are made up; each combined file says so once.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from p6ri.domain.voices import DEFAULT_VOICE  # noqa: E402
from p6ri.adapters.speech_vachana import (LOUDNESS, RATE, VachanaSpeech,  # noqa: E402
                                         recording)

HOME = ROOT / "data" / "voice"
OUT = HOME / "out"
# Approved sounds for letter names: a person's recording (personal data) or a synthetic take
# that a person listened to and accepted. Never in Git.
CLIPS = Path(os.environ.get("P6RI_VOICE_CLIPS", HOME / "clips" / DEFAULT_VOICE))
# Keep model downloads and caches inside the ignored data folder; send no usage reports.
os.environ.setdefault("HF_HOME", str(HOME / "hf"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("PYTHAINLP_DATA", str(HOME / "pythainlp"))
os.environ.setdefault("PYTHAINLP_OFFLINE", "1")

SENTENCES = {
    "00-notice": "ข้อความต่อไปนี้เป็นข้อมูลสมมติ ใช้ทดสอบเสียงเท่านั้น",
    "01-plain": "สวัสดีครับ ต้องการสอบถามเรื่องใด เลือกหัวข้อด้านล่างได้เลยครับ",
    "02-abbrev": "ท่านเป็นสมาชิก กบข. หรือไม่ กรุณาตอบว่าเป็น หรือไม่เป็น",
    "03-section": "ดูรายละเอียดในมาตรา ๕๗/๑ และมาตรา 65/2",
    "04-money": "วงเงินสมมติไม่เกิน 200,000 บาท รวมแล้วไม่เกิน ๕๐๐,๐๐๐ บาท",
    "05-percent": "อัตราสมมติร้อยละ 30 หรือ 12.5% ของเงินเดือน",
    "06-years": "ผู้มีเวลาราชการ 10-24 ปี และอายุครบ 60 ปีบริบูรณ์",
    "07-date": "มีผลตั้งแต่วันที่ 1 ต.ค. 2569 เป็นต้นไป",
    "08-police": "ติดต่อ ฝอ. ภ.จว. หรือ ตำรวจภูธรภาค 6 โทร 0-5600-0000",
    "09-negation": "สิทธินี้ไม่รวมถึงผู้ที่ไม่ได้เป็นสมาชิก เว้นแต่มีกำหนดไว้เป็นอย่างอื่น",
    "10-answer": ("กรณีนี้เป็นข้อมูลสมมติ ผู้ยื่นคำขอจะได้รับแจ้งผลภายในสิบห้าวันทำการ "
                  "หากเอกสารไม่ครบ เจ้าหน้าที่จะติดต่อกลับ กดอ่านฉบับเต็มเพื่อดูเงื่อนไขทั้งหมด"),
    "11-either-or": "ได้รับ ช.ค.บ. แล้วหรือไม่ ใช่หรือไม่ ใน ภ.6",
    "12-long": ("กรณีสมมตินี้มีสามขั้นตอน ขั้นแรกเตรียมบัตรประจำตัวและสมุดบัญชีธนาคาร "
                "ขั้นที่สองกรอกแบบคำขอแล้วส่งให้เจ้าหน้าที่ตรวจสอบ หากพบข้อผิดพลาดจะส่งคืนเพื่อแก้ไข "
                "ขั้นสุดท้ายรอรับหนังสือแจ้งผลทางไปรษณีย์ ระหว่างนี้สามารถโทรสอบถามความคืบหน้าได้ในเวลาราชการ "
                "ผู้ที่ไม่สะดวกมาด้วยตนเองอาจมอบอำนาจให้ผู้อื่นดำเนินการแทนได้"),
}
# The voice in use is an administrator's setting (voice.name). Run with --all to compare others.
CHOSEN = {"engine": "vachana", "voice": DEFAULT_VOICE}
COMPARISON = {
    "paradee-small": ("makham_paradee", {}),
    "makham-female": ("makham", {"speaker_idx": "newvoice_female"}),
    "makham-male": ("makham", {"speaker_idx": "newvoice_male"}),
    "vachana-female": ("vachana", {"speaker_idx": "th_f_1"}),
}
VOICES = {"chosen": (CHOSEN["engine"], {"speaker_idx": CHOSEN["voice"]}),
          **(COMPARISON if "--all" in sys.argv else {})}


def recording_for(name: str):
    return recording(CLIPS, name)


class Vachana:
    """VachanaTTS behind the same call as the other voices."""

    def __init__(self) -> None:
        self._speech = VachanaSpeech(CHOSEN["voice"], HOME / "vachana", CLIPS)

    def tts(self, text: str, return_type: str = "waveform", speaker_idx: str = ""):
        return self._speech.waveform(text, speaker_idx)


def sounds(engine: str, text: str) -> str:
    """The sound units an engine will pronounce."""
    if engine == "vachana":
        from vachanatts.th_phonemizer import phonemizer

        return " ".join("".join(sentence) for sentence in phonemizer(text))
    from pythaitts.pretrained.makham import MakHamTTS

    return MakHamTTS()._text_to_phonemes(text)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    import numpy
    import soundfile
    from pythaitts import TTS, preprocess_text
    from p6ri.adapters.speech_text import (Unspeakable, clip_name, negation_kept, speech_parts,
                                           speech_text)

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found")
    OUT.mkdir(parents=True, exist_ok=True)
    spoken = {k: speech_text(v) for k, v in SENTENCES.items()}
    for name, text in spoken.items():  # checked with the chosen voice's own dictionary
        if not negation_kept(text, sounds(CHOSEN["engine"], text)):
            raise Unspeakable(f"{name}: a negation would be pronounced wrongly")
    results = {"read_as": spoken, "library_would_read": {k: preprocess_text(v) for k, v in SENTENCES.items()},
               "voices": {}}
    engines: dict[str, object] = {}
    missing: set[str] = set()
    for voice, (model, options) in VOICES.items():
        started = time.perf_counter()
        engine = engines.get(model) or engines.setdefault(
            model, Vachana() if model == "vachana" else TTS(pretrained=model))
        load_seconds = time.perf_counter() - started
        files = []
        for name, text in SENTENCES.items():
            wav, m4a = OUT / f"{voice}-{name}.wav", OUT / f"{voice}-{name}.m4a"
            started = time.perf_counter()
            pieces = []
            for part in speech_parts(text):
                audio = None
                if part.letters:
                    audio = recording_for(clip_name(part))
                    if audio is None:
                        missing.add(clip_name(part))
                if audio is None:
                    audio = engine.tts(part.text, return_type="waveform", **options)
                pieces += [audio, numpy.zeros(int(RATE * part.pause), dtype="float32")]
            soundfile.write(wav, numpy.concatenate(pieces[:-1]), RATE)
            seconds = time.perf_counter() - started
            audio, rate = soundfile.read(wav)
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(wav), "-af", LOUDNESS,
                            "-ar", str(RATE), "-c:a", "aac", "-b:a", "64k", str(m4a)], check=True)
            files.append({"name": name, "characters": len(text), "audio_seconds": len(audio) / rate,
                          "synth_seconds": seconds, "m4a_bytes": m4a.stat().st_size,
                          "peak": float(abs(audio).max())})
            wav.unlink()
        # one file per voice to listen through
        listing = OUT / f"{voice}.txt"
        listing.write_text("".join(f"file '{voice}-{n}.m4a'\n" for n in SENTENCES), encoding="utf-8")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i",
                        str(listing), "-c", "copy", str(OUT / f"ALL-{voice}.m4a")], check=True)
        listing.unlink()
        results["voices"][voice] = {"load_seconds": load_seconds, "files": files}
        audio_total = sum(f["audio_seconds"] for f in files)
        synth_total = sum(f["synth_seconds"] for f in files)
        print(f"{voice}: load {load_seconds:.1f}s, {audio_total:.0f}s of audio in {synth_total:.1f}s, "
              f"{sum(f['m4a_bytes'] for f in files) / 1024:.0f} KB, "
              f"{sum(f['characters'] for f in files) / audio_total:.1f} characters per second")
    if missing:
        print("NOT RELIABLE, no recording yet (synthetic voice used):", ", ".join(sorted(missing)))
    results["missing_recordings"] = sorted(missing)
    (OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    print(*(f"{k}: {v}" for k, v in results["read_as"].items()), sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
