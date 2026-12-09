"""The Google speech adapter, with a fake transport: no network, no key, no cost."""

import base64
import io
import json
import wave
from datetime import datetime, timezone

import pytest

from p6ri.adapters.speech_google import API, GoogleSpeech, QuotaReached, Usage, load_api_key, sentences
from p6ri.adapters.speech_text import Unspeakable


def wav_bytes(seconds: float = 0.5, rate: int = 24_000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(rate)
        target.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


class Fake:
    def __init__(self):
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, json.loads(body)))
        return {"audioContent": base64.b64encode(wav_bytes()).decode()}


def speech(tmp_path, fake, limit=900_000, now=None):
    usage = Usage(tmp_path / "usage.json", limit, now or (lambda: datetime(2026, 12, 9, tzinfo=timezone.utc)))
    return GoogleSpeech("secret-key-value", "th-TH-Test", usage, transport=fake, convert=False), usage


def test_the_request_names_the_voice_sends_the_key_in_a_header_and_the_length_comes_from_the_audio(tmp_path):
    fake = Fake()
    engine, usage = speech(tmp_path, fake)
    assert engine.synthesize("สวัสดีครับ", tmp_path / "out" / "a.m4a") == 500
    url, headers, body = fake.calls[0]
    assert url == API and "secret-key-value" not in url and headers["X-Goog-Api-Key"] == "secret-key-value"
    assert body["voice"] == {"languageCode": "th-TH", "name": "th-TH-Test"} and body["audioConfig"]["audioEncoding"] == "LINEAR16"
    assert (tmp_path / "out" / "a.m4a").is_file() and usage.used() == len("สวัสดีครับ")
    assert "secret-key-value" not in repr(engine)


def test_the_monthly_limit_stops_the_call_before_it_is_made_and_a_new_month_starts_again(tmp_path):
    fake = Fake()
    engine, usage = speech(tmp_path, fake, limit=12)
    engine.synthesize("สวัสดีครับ", tmp_path / "a.m4a")  # 10 characters
    with pytest.raises(QuotaReached):
        engine.synthesize("สวัสดีครับ", tmp_path / "b.m4a")
    assert len(fake.calls) == 1 and usage.used() == 10  # the refused text was not sent and not counted
    january = Usage(tmp_path / "usage.json", 12, lambda: datetime(2027, 1, 2, tzinfo=timezone.utc))
    assert january.used() == 0


def test_a_text_too_long_for_one_request_is_refused_without_a_call_or_a_count(tmp_path):
    fake = Fake()
    engine, usage = speech(tmp_path, fake)
    with pytest.raises(Unspeakable):
        engine.synthesize("ก" * 1600, tmp_path / "a.m4a")
    assert not fake.calls and usage.used() == 0


def test_the_key_comes_from_the_env_file_and_is_required(tmp_path):
    (tmp_path / ".env").write_text("GOOGLE_TTS_API_KEY=from-file\n", encoding="utf-8")
    assert load_api_key(tmp_path, {}) == "from-file"
    with pytest.raises(RuntimeError, match="GOOGLE_TTS_API_KEY"):
        load_api_key(tmp_path / "none", {})


def test_long_thai_text_gets_full_stops_at_its_spaces_so_no_sentence_is_too_long():
    text = " ".join(["วลีสั้นๆ ที่ยาวพอสมควรสำหรับทดสอบการแบ่ง"] * 12)
    out = sentences(text)
    assert all(len(part) <= 110 for part in out.split(". ")) and out.count(". ") >= 3
    assert sentences("สวัสดีค่ะ") == "สวัสดีค่ะ"  # a short text is left as it is
