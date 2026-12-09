"""Collectors for this computer and the local stores. Standard library only, no raw user data.

Each reports what its source really supports; anything else is UNKNOWN with the reason.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import sqlite3
import sys
import time
from collections.abc import Callable
from pathlib import Path

from p6ri.domain.resources import CRITICAL, OK, WARN, Measure, judged, unknown
from p6ri.domain.voices import is_cloud


class Host:
    group, name = "RES-01", "เครื่อง"

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def collect(self) -> list[Measure]:
        found = [Measure("RES-01", "จำนวนแกนประมวลผล", float(os.cpu_count() or 0), "แกน")]
        if hasattr(os, "getloadavg"):
            load = os.getloadavg()[0] / (os.cpu_count() or 1) * 100
            found.append(Measure("RES-01", "ภาระ CPU เฉลี่ย 1 นาที", round(load), "%",
                                 judged(load, 80, 95)))
        else:
            found.append(unknown("RES-01", "ภาระ CPU", "เครื่องนี้ไม่มีค่าเฉลี่ยให้อ่านโดยไม่ลงแพ็กเกจ"))
        found.append(memory())
        usage = shutil.disk_usage(self._folder)
        used = usage.used / usage.total * 100
        found.append(Measure("RES-03", "ดิสก์ใช้ไป", round(used), "%", judged(used, 80, 90),
                             f"ว่าง {usage.free / 1e9:.0f} GB"))
        return found


def memory() -> Measure:
    name = "หน่วยความจำใช้ไป"
    if sys.platform == "win32":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (f"v{i}", ctypes.c_ulonglong) for i in range(7)]

        status = Status(length=ctypes.sizeof(Status))
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return unknown("RES-02", name, "Windows ไม่ให้ค่า")
        used = float(status.load)
    elif Path("/proc/meminfo").is_file():
        values = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        total = int(values["MemTotal"].split()[0])
        used = (1 - int(values["MemAvailable"].split()[0]) / total) * 100
    else:
        return unknown("RES-02", name, "ระบบนี้ไม่รองรับ")
    return Measure("RES-02", name, round(used), "%", judged(used, 85, 95))


class Stores:
    """Database size and health, waiting messages, and deliveries nobody confirmed."""

    group, name = "RES-04", "ฐานข้อมูล"

    def __init__(self, state: Path, knowledge: Path) -> None:
        self._files = {"ฐานสถานะ": state, "ฐานความรู้": knowledge}

    def collect(self) -> list[Measure]:
        found = []
        for label, path in self._files.items():
            if not path.is_file():
                found.append(unknown("RES-04", label, "ไม่มีไฟล์"))
                continue
            with _read(path) as c:
                healthy = c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            found.append(Measure("RES-04", label, round(path.stat().st_size / 1e6, 1), "MB",
                                 OK if healthy else CRITICAL, "" if healthy else "ตรวจไม่ผ่าน"))
        state = self._files["ฐานสถานะ"]
        if state.is_file():
            with _read(state) as c:
                waiting = c.execute("SELECT COUNT(*) FROM inbox WHERE status='received'").fetchone()[0]
                unsure = c.execute("SELECT COUNT(*) FROM outbox WHERE status='uncertain'").fetchone()[0]
                talks = c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            found += [
                Measure("RES-11", "ข้อความรอประมวลผล", float(waiting), "ข้อ", judged(waiting, 5, 50)),
                Measure("RES-09", "ส่งคำตอบแล้วไม่ได้รับการยืนยัน", float(unsure), "ข้อ",
                        WARN if unsure else OK),
                Measure("RES-10", "บทสนทนาที่เก็บบริบท", float(talks), "ราย")]
        return found


def _read(path: Path):
    """A connection that cannot change anything and is closed afterwards."""
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)

    class Closing:
        def __enter__(self):
            return connection

        def __exit__(self, *_):
            connection.close()

    return Closing()


class AiSpend:
    """Our own ledger against what the provider says it billed."""

    group, name = "RES-08", "ค่า AI"

    def __init__(self, ledger, billed: Callable[[], float] | None = None) -> None:
        self._ledger, self._billed = ledger, billed

    def collect(self) -> list[Measure]:
        used, limit = self._ledger.used(), self._ledger.limit
        share = used / limit * 100 if limit else 100.0
        found = [Measure("RES-08", "ใช้ไปเดือนนี้ (บัญชีของเรา)", round(used, 4), "USD",
                         judged(share, 70, 90), f"งบ {limit:g} USD")]
        if self._billed is None:
            return [*found, unknown("RES-07", "ยอดที่ผู้ให้บริการเรียกเก็บ", "ไม่ได้เชื่อมต่อ")]
        try:
            billed = self._billed()
        except Exception as error:
            return [*found, unknown("RES-07", "ยอดที่ผู้ให้บริการเรียกเก็บ", type(error).__name__)]
        gap = billed - used
        return [*found,
                Measure("RES-07", "ยอดที่ผู้ให้บริการเรียกเก็บเดือนนี้", round(billed, 4), "USD"),
                Measure("RES-08", "ส่วนต่างจากบัญชีของเรา", round(gap, 4), "USD",
                        WARN if gap > 0.05 else OK, "ผู้ให้บริการสูงกว่า" if gap > 0.05 else "")]


class VoiceModels:
    group, name = "RES-06", "เสียง"

    def __init__(self, models: Path, voice: str, worker=None) -> None:
        self._models, self._voice, self._worker = models, voice, worker

    def collect(self) -> list[Measure]:
        installed = sorted(p.stem for p in self._models.glob("*.onnx"))
        cloud = is_cloud(self._voice)  # made ahead of time by a service: no model file here
        ready = cloud or self._voice in installed
        loaded = ("ไม่ใช้โมเดลในเครื่อง (เสียงจากบริการคลาวด์ สร้างล่วงหน้า)" if cloud
                  else "ไม่ทราบ (อยู่ในโปรเซสบอท)" if self._worker is None
                  else "โหลดอยู่" if self._worker.loaded() else "ยังไม่โหลด")
        return [Measure("RES-06", "เสียงที่ตั้งไว้", self._voice, status=OK if ready else CRITICAL,
                        note="เสียงจากบริการคลาวด์" if cloud else "ติดตั้งแล้ว" if ready else "ไม่พบไฟล์โมเดล"),
                Measure("RES-06", "สถานะโมเดลเสียง", loaded)]


class Backups:
    group, name = "RES-12", "สำรองข้อมูล"

    def __init__(self, folder: Path, now: Callable[[], float] = time.time) -> None:
        self._folder, self._now = folder, now

    def collect(self) -> list[Measure]:
        files = list(self._folder.glob("*.db"))
        if not files:
            return [Measure("RES-12", "สำรองฐานความรู้ล่าสุด", None, status=CRITICAL, note="ไม่มีเลย")]
        hours = (self._now() - max(f.stat().st_mtime for f in files)) / 3600
        return [Measure("RES-12", "สำรองฐานความรู้ล่าสุดเมื่อ", round(hours, 1), "ชั่วโมงก่อน",
                        judged(hours, 48, 168), f"{len(files)} ชุด")]


class NotConnected:
    """A resource the design names but nothing can read yet."""

    def __init__(self, group: str, name: str, why: str) -> None:
        self.group, self.name, self._why = group, name, why

    def collect(self) -> list[Measure]:
        return [unknown(self.group, self.name, self._why)]
