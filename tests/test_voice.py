"""Voice in the answer path. All content is made up; no speech engine is needed."""

import sys
import threading
import urllib.error
import urllib.request

import pytest

from p6ri.adapters.audio_catalog import AudioCatalog
from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.adapters.memory import InMemorySessions
from p6ri.adapters.speech_text import Unspeakable, speech_text
from p6ri.adapters.speech_worker import WorkerSpeech
from p6ri.composition import build_gateway
from p6ri.domain.theme import SYSTEM_ADMIN
from p6ri.infrastructure.webhook_server import create_server
from p6ri.presentation.line import messages, with_audio
from p6ri.presentation.view import listening_text
from test_knowledge_db import CLOCK, QUESTION, approve, base  # noqa: F401

SPOKEN = "ฉบับฟังสมมติ ไม่เกิน 200 บาท"
VOICE = "th_m_1"


@pytest.fixture
def catalog(base, tmp_path):  # noqa: F811
    return AudioCatalog(base.path, tmp_path / "audio")


def generate(catalog, text, voice=VOICE):
    path = catalog.path_for(text, voice)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"0123456789")
    catalog.add(text, voice, 1200)
    return catalog.key(text, voice)


def release(base, **extra):  # noqa: F811
    base.release([("A", approve(base, **extra))], "หัวหน้า")


def gateway(base, catalog, enabled=True):  # noqa: F811
    built = build_gateway(KnowledgeRepository(base), CLOCK, sessions=InMemorySessions(), audio=catalog)
    if enabled:
        built.execute("config.set", {"voice.enabled": "true"}, role=SYSTEM_ADMIN)
    return built


def test_only_the_experts_spoken_version_of_an_answer_is_heard(base, catalog):  # noqa: F811
    release(base)
    assert listening_text(gateway(base, catalog).chat("u", QUESTION)) == ""  # full text is never read
    release(base, spoken=SPOKEN)
    target = gateway(base, catalog)
    reply = target.chat("u", QUESTION)
    assert reply["answers"][0]["spoken"] == SPOKEN and listening_text(reply) == SPOKEN


def test_audio_is_used_only_after_a_person_approves_it(base, catalog):  # noqa: F811
    release(base, spoken=SPOKEN)
    target = gateway(base, catalog)
    key = generate(catalog, SPOKEN)
    find = lambda: target.execute("voice.find", {"text": SPOKEN})["code"]
    assert find() == "no_audio" and catalog.read(f"{key}.m4a") is None
    with pytest.raises(ValueError, match="name"):
        catalog.approve([key], " ")
    assert catalog.approve([key], "ผู้ฟัง") == 1
    assert find() == "audio" and catalog.read(f"{key}.m4a") == b"0123456789"
    (catalog.folder / f"{key}.m4a").write_bytes(b"changed")
    assert catalog.read(f"{key}.m4a") is None  # not the file that was approved


def test_changed_text_or_voice_never_reuses_audio_and_voice_can_be_off(base, catalog, tmp_path):  # noqa: F811
    catalog.approve([generate(catalog, SPOKEN)], "ผู้ฟัง")
    assert catalog.find(SPOKEN, VOICE) and not catalog.find(SPOKEN.replace("200", "300"), VOICE)
    assert not catalog.find(SPOKEN, "th_f_1")
    off = gateway(base, catalog, enabled=False)
    assert off.execute("voice.find", {"text": SPOKEN})["code"] == "no_audio"


def test_the_user_can_turn_audio_off_and_on(base, catalog):  # noqa: F811
    release(base, spoken=SPOKEN)
    target = gateway(base, catalog)
    assert listening_text(target.chat("u", "ปิดเสียง")) == ""
    assert listening_text(target.chat("u", QUESTION)) == ""
    assert listening_text(target.chat("other", QUESTION)) == SPOKEN
    target.chat("u", "เปิดเสียง")
    assert listening_text(target.chat("u", QUESTION)) == SPOKEN


def test_line_message_keeps_all_text_and_offers_mute():
    result = {"answers": [], "text": "ข้อความ", "choices": [], "data": {}}
    built = with_audio(messages(result), "https://x.test", {"file": "a" * 32 + ".m4a",
                                                           "duration_ms": "1200"})
    assert [m["type"] for m in built] == ["audio", "text"]
    assert built[0] == {"type": "audio", "originalContentUrl": f"https://x.test/audio/{'a' * 32}.m4a",
                        "duration": 1200}
    assert built[1]["quickReply"]["items"][-1]["action"]["text"] == "ปิดเสียง"
    full = [{"type": "text", "text": str(i)} for i in range(5)]
    assert with_audio(full, "https://x.test", {"file": "f", "duration_ms": "1"}) == full


def test_server_serves_only_approved_audio(catalog):
    key = generate(catalog, SPOKEN)
    server = create_server(lambda *a: (200, []), lambda m: None, port=0, audio=catalog.read)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/audio/{key}.m4a"

    def get(address, **headers):
        try:
            with urllib.request.urlopen(urllib.request.Request(address, headers=headers)) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as error:
            return error.code, b""

    try:
        assert get(url)[0] == 404
        catalog.approve([key], "ผู้ฟัง")
        assert get(url) == (200, b"0123456789")
        assert get(url, Range="bytes=2-4") == (206, b"234")
        assert get(url.replace("/audio/", "/audio/../"))[0] == 404
    finally:
        server.shutdown()
        server.server_close()


def test_a_short_unverified_draft_is_read_only_while_the_administrator_allows_it(base, catalog):  # noqa: F811
    result = {"answers": [{"text": "ตัวบทสมมติ 200 บาท", "spoken": "", "unverified": True}], "data": {}}
    wanted = listening_text(result)
    assert wanted.endswith("ตัวบทสมมติ 200 บาท") and wanted != "ตัวบทสมมติ 200 บาท"  # warning first
    result["answers"][0]["text"] = "ก" * 601
    assert listening_text(result) == ""
    catalog.approve([generate(catalog, wanted)], "ผู้ฟัง")
    target = gateway(base, catalog)
    find = lambda: target.execute("voice.find", {"text": wanted, "test_draft": "yes"})["code"]
    assert find() == "no_audio"
    target.execute("config.set", {"voice.test_drafts": "true"}, role=SYSTEM_ADMIN)
    assert find() == "audio"


class FakeSpeech:
    def __init__(self):
        self.made = []

    def synthesize(self, text, voice, target):
        self.made.append(text)
        target.write_bytes(b"live")
        return 900


def test_live_audio_is_made_once_but_never_for_a_released_answer(base, catalog):  # noqa: F811
    speech = FakeSpeech()
    live = AudioCatalog(base.path, catalog.folder, speech)
    target = gateway(base, live)
    find = lambda **extra: target.execute("voice.find", {"text": SPOKEN, **extra})["code"]
    assert find() == "no_audio" and not speech.made  # switched off
    target.execute("config.set", {"voice.live": "true"}, role=SYSTEM_ADMIN)
    assert find(released="yes") == "no_audio" and not speech.made
    assert find() == "audio" and find() == "audio" and len(speech.made) == 1
    assert find(released="yes") == "no_audio"  # nobody listened to that file
    target.execute("config.set", {"voice.live": "false"}, role=SYSTEM_ADMIN)
    assert find() == "no_audio"


def test_the_speech_process_answers_line_by_line_and_failures_leave_text_only(tmp_path):
    script = tmp_path / "fake.py"
    script.write_text("import sys, json\n"
                      "for line in sys.stdin:\n"
                      "    text = json.loads(line)['text']\n"
                      "    answer = {'unspeakable': 'x'} if text == 'no' else {'ms': len(text)}\n"
                      "    print(json.dumps(answer), flush=True)\n", encoding="utf-8")
    speech = WorkerSpeech([sys.executable, str(script)], timeout=20)
    try:
        assert speech.synthesize("abc", VOICE, tmp_path / "a") == 3
        with pytest.raises(Unspeakable):
            speech.synthesize("no", VOICE, tmp_path / "a")
        assert speech.synthesize("abcd", VOICE, tmp_path / "a") == 4
    finally:
        speech.close()
    with pytest.raises(RuntimeError):
        WorkerSpeech([sys.executable, "-c", "pass"], timeout=20).synthesize("a", VOICE, tmp_path / "a")


def test_footnote_marks_are_not_spoken_but_a_sum_is_not_guessed():
    assert "*" not in speech_text('มาตรา 17* ข้อความ\n*"คำ"')
    with pytest.raises(Unspeakable):
        speech_text("2*3")


def test_the_administrator_chooses_the_voice_and_words_follow_it(base, catalog):  # noqa: F811
    catalog.approve([generate(catalog, SPOKEN)], "ผู้ฟัง")
    target = gateway(base, catalog)
    find = lambda: target.execute("voice.find", {"text": SPOKEN})["code"]
    assert find() == "audio" and target.chat("u", "ขอบคุณครับ")["text"].startswith("ยินดีครับ")
    change = {"voice.name": "th_f_1"}
    assert target.execute("config.set", change)["kind"] == "error"  # not an administrator
    target.execute("config.set", change, role=SYSTEM_ADMIN)
    assert find() == "no_audio"  # nobody has approved this voice's audio yet
    assert target.chat("u", "ขอบคุณครับ")["text"].startswith("ยินดีค่ะ")
    assert target.chat("u", "สวัสดี")["text"].startswith("สวัสดีค่ะ")
    refused = target.execute("config.set", {"voice.name": "unknown"}, role=SYSTEM_ADMIN)
    assert refused["kind"] == "error"
