"""A voice made ahead of time by a cloud service is a normal choice for the administrator and needs no local model."""

from p6ri.adapters.resource_collectors import VoiceModels
from p6ri.domain.resources import CRITICAL, OK
from p6ri.domain.voices import CLOUD_VOICES, VOICES, is_cloud, particle


def test_a_cloud_voice_is_listed_has_a_gender_word_and_is_not_judged_by_model_files(tmp_path):
    assert "g_f_1" in VOICES and is_cloud("g_f_1") and not is_cloud("th_m_1")
    assert CLOUD_VOICES["g_f_1"].startswith("th-TH-") and particle("g_f_1") == "ค่ะ"
    measure = VoiceModels(tmp_path, "g_f_1").collect()[0]
    assert measure.status == OK and "คลาวด์" in measure.note
    assert VoiceModels(tmp_path, "th_m_1").collect()[0].status == CRITICAL  # a local voice still needs its files
