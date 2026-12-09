"""Azure adapter and the rotation between free services, with fake transports: no network, no key, no cost."""

import base64
from datetime import datetime, timezone

import pytest
from test_speech_google import Fake, wav_bytes

from p6ri.adapters.speech_azure import AzureSpeech, load_credentials
from p6ri.adapters.speech_common import QuotaReached, Usage
from p6ri.adapters.speech_google import GoogleSpeech
from p6ri.adapters.speech_rotating import RotatingSpeech

NOW = lambda: datetime(2026, 12, 9, tzinfo=timezone.utc)  # noqa: E731


class AzureFake:
    def __init__(self):
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, body.decode("utf-8")))
        return wav_bytes()


def pair(tmp_path, google_limit=1000, azure_limit=500, azure=None, google=None):
    g = GoogleSpeech("g-key", "th-TH-G", Usage(tmp_path / "g.json", google_limit, NOW), transport=google or Fake(), convert=False)
    a = AzureSpeech("a-key", "southeastasia", "th-TH-PremwadeeNeural", Usage(tmp_path / "a.json", azure_limit, NOW),
                    transport=azure or AzureFake(), convert=False)
    return g, a


def test_azure_sends_ssml_with_the_key_in_a_header_and_escapes_the_text(tmp_path):
    fake = AzureFake()
    _, azure = pair(tmp_path, azure=fake)
    assert azure.synthesize("สวัสดีครับ", tmp_path / "a.m4a") == 500
    azure.wav("ก & ข")  # what is said is escaped for the XML, whatever it contains
    url, headers, body = fake.calls[-1]
    assert url.startswith("https://southeastasia.tts.speech.microsoft.com/") and "a-key" not in url
    assert headers["Ocp-Apim-Subscription-Key"] == "a-key" and "name='th-TH-PremwadeeNeural'" in body and "&amp;" in body
    assert "a-key" not in repr(azure)


def test_the_service_with_more_of_its_limit_left_goes_first_so_both_free_allowances_are_used(tmp_path):
    g, a = pair(tmp_path, google_limit=1000, azure_limit=500)
    rotation = RotatingSpeech([g, a])
    for n in range(6):
        rotation.synthesize("สวัสดีครับ", tmp_path / f"{n}.m4a")  # 10 characters each
    used = {name: ok for name, ok in [(e.name, e.usage.used()) for e in (g, a)]}
    assert used["google"] > used["azure"] > 0  # Google has the bigger allowance, so it takes the larger share
    shares = [e.usage.used() / e.usage.limit for e in (g, a)]
    assert abs(shares[0] - shares[1]) <= 10 / 500  # both filled at the same rate, within one text


def test_a_service_at_its_limit_or_failing_is_skipped_and_when_none_is_left_the_job_stops(tmp_path):
    g, a = pair(tmp_path, google_limit=5, azure_limit=100)
    rotation = RotatingSpeech([g, a])
    rotation.synthesize("สวัสดีครับ", tmp_path / "a.m4a")  # Google's 5 characters cannot take it
    assert rotation.log == [("google", "limit reached"), ("azure", "ok")]

    def broken(*args):
        raise OSError("down")

    g2, a2 = pair(tmp_path / "x", google=broken, azure=broken)
    rotation = RotatingSpeech([g2, a2])
    with pytest.raises(QuotaReached):
        rotation.synthesize("สวัสดีครับ", tmp_path / "b.m4a")
    assert {name for name, _ in rotation.log} == {"google", "azure"} and all(o.startswith("failed") for _, o in rotation.log)


def test_credentials_come_from_the_env_file_and_both_are_required(tmp_path):
    (tmp_path / ".env").write_text("AZURE_SPEECH_KEY=k\nAZURE_SPEECH_REGION=southeastasia\n", encoding="utf-8")
    assert load_credentials(tmp_path, {}) == ("k", "southeastasia")
    (tmp_path / ".env").write_text("AZURE_SPEECH_KEY=k\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="AZURE_SPEECH_REGION"):
        load_credentials(tmp_path, {})
