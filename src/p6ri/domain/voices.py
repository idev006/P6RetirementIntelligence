"""Voices a system administrator may choose from. Add one only after its files are installed."""

from __future__ import annotations

VOICES = {  # id: (label, gender)
    "th_f_1": ("หญิง 1 (VachanaTTS)", "female"),
    "th_m_1": ("ชาย 1 (VachanaTTS)", "male"),
    "g_f_1": ("หญิงสาว (Google Chirp 3 HD)", "female"),
}
CLOUD_VOICES = {"g_f_1": "th-TH-Chirp3-HD-Leda"}  # Leda: chosen by the owner by ear from four young female voices  # voices made by a cloud service ahead of time: id -> the service's voice name


def is_cloud(voice: str) -> bool:
    return voice in CLOUD_VOICES
DEFAULT_VOICE = "th_m_1"
PARTICLE = "{p}"  # in fixed system messages, so that words and voice agree


def particle(voice: str) -> str:
    return "ค่ะ" if VOICES.get(voice, ("", ""))[1] == "female" else "ครับ"
