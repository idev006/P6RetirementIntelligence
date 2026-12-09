"""Speech made while answering: cloud voice through Google (fake here), cached by the catalog, never past the limit."""

from datetime import datetime, timezone

import pytest
from test_knowledge_db import base  # noqa: F401
from test_speech_google import Fake

from p6ri.adapters.audio_catalog import UNHEARD, AudioCatalog
from p6ri.adapters.speech_common import QuotaReached, Usage
from p6ri.adapters.speech_google import GoogleSpeech
from p6ri.adapters.speech_router import VoiceSpeech

TEXT = "สวัสดีค่ะ พิมพ์คำถามได้เลย"


def router(tmp_path, fake, limit=900_000):
    usage = Usage(tmp_path / "u.json", limit, lambda: datetime(2026, 12, 9, tzinfo=timezone.utc))
    return VoiceSpeech(None, lambda voice: GoogleSpeech("k", "th-TH-Test", usage, transport=fake, convert=False)), usage


def test_a_clip_made_while_answering_is_found_again_and_the_service_is_called_only_once(base, tmp_path):  # noqa: F811
    fake = Fake()
    speech, usage = router(tmp_path, fake)
    catalog = AudioCatalog(base.path, tmp_path / "audio", speech)
    first = catalog.make(TEXT, "g_f_1")
    again = catalog.make(TEXT, "g_f_1")
    assert first is not None and again == first
    assert len(fake.calls) == 1 and usage.used() == len(TEXT)  # the second request used the stored file: nothing sent, nothing counted
    assert catalog.find(TEXT, "g_f_1") is None and catalog.find(TEXT, "g_f_1", unheard=True) == first  # made without a listener
    assert UNHEARD  # the marker of audio nobody has heard


def test_at_the_monthly_limit_or_without_a_service_the_answer_stays_text(base, tmp_path):  # noqa: F811
    fake = Fake()
    speech, _ = router(tmp_path, fake, limit=5)
    assert AudioCatalog(base.path, tmp_path / "a1", speech).make(TEXT, "g_f_1") is None and not fake.calls
    assert AudioCatalog(base.path, tmp_path / "a2", VoiceSpeech(None, None)).make(TEXT, "g_f_1") is None
    assert AudioCatalog(base.path, tmp_path / "a3", VoiceSpeech(None, None)).make(TEXT, "th_m_1") is None  # no local voice installed


def test_a_local_voice_still_goes_to_the_local_worker(tmp_path):
    class Local:
        def synthesize(self, text, voice, target):
            return 1234

        def loaded(self):
            return True

    speech = VoiceSpeech(Local(), None)
    assert speech.synthesize("ก", "th_m_1", tmp_path / "a.m4a") == 1234 and speech.loaded()
    with pytest.raises(RuntimeError):
        speech.synthesize("ก", "g_f_1", tmp_path / "b.m4a")  # a cloud voice without a cloud service is an error, not a guess
    with pytest.raises(QuotaReached):
        router(tmp_path, Fake(), limit=1)[0].synthesize(TEXT, "g_f_1", tmp_path / "c.m4a")
