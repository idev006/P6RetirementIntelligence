"""Composition root (DEV-01): wire adapters, engines, core, gateway and shell.

Run:  python -m p6ri.composition              synthetic demo data
      python -m p6ri.composition --poc FILE   local unreviewed POC data (preview mode)
"""

from __future__ import annotations

import json
import logging
import secrets
import sys
import tempfile
import threading
import webbrowser
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from p6ri.adapters.audio_catalog import AudioCatalog
from p6ri.adapters.speech_common import Usage
from p6ri.adapters.speech_google import MONTHLY_LIMIT as GOOGLE_MONTHLY_LIMIT
from p6ri.adapters.speech_google import GoogleSpeech
from p6ri.adapters.speech_google import load_api_key as load_google_key
from p6ri.adapters.speech_router import VoiceSpeech
from p6ri.adapters.meaning_worker import WorkerMeaning
from p6ri.adapters.speech_worker import WorkerSpeech
from p6ri.adapters.document_files import DocumentFiles
from p6ri.adapters.config_store import InMemoryConfigStore, SqliteConfigStore
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository
from p6ri.adapters.line_api import LineClient, load_line_config
from p6ri.adapters.memory import (InMemoryFaqRepository, InMemoryGaps, InMemoryInbox,
                                  InMemorySessions, synthetic_faq)
from p6ri.adapters.openrouter import OpenRouterChooser, billed_this_month, load_api_key
from p6ri.adapters.poc_file import PocFileRepository
from p6ri.adapters.resource_collectors import (AiSpend, Backups, Host, NotConnected, Stores,
                                               VoiceModels)
from p6ri.adapters.settings import load_settings
from p6ri.adapters.staff_store import SqliteStaff
from p6ri.adapters.sqlite_store import (Database, SqliteBudgetLedger, SqliteGaps, SqliteGuests,
                                        SqliteInbox, SqliteJobRuns,
                                        SqliteOutbox, SqliteQuestions,
                                        SqliteSessions)
from p6ri.application.config_service import ConfigService
from p6ri.application.engines.answer import AnswerEngine
from p6ri.application.engines.config import ConfigEngine
from p6ri.application.engines.daily import DailyEngine
from p6ri.application.engines.theme import ThemeEngine
from p6ri.application.engines.voice import VoiceEngine
from p6ri.adapters.benefit_rules import load_rules
from p6ri.application.engines.calculator import CalculatorEngine
from p6ri.application.engines.resources import ResourceEngine
from p6ri.application.engines.retrieval import RetrievalEngine
from p6ri.application.engines.insight import InsightEngine
from p6ri.application.engines.staff import StaffEngine
from p6ri.application.engines.studio import StudioEngine
from p6ri.application.ports import (BudgetLedger, Chooser, Clock, FaqRepository, GapLog,
                                    ConfigStore, SessionStore)
from p6ri.domain.ai_policy import parse_ai_policy
from p6ri.domain.config import DEFAULTS
from p6ri.domain.faq import Condition, SearchEntry
from p6ri.domain.theme import SYSTEM_ADMIN
from p6ri.domain.voices import CLOUD_VOICES, is_cloud
from p6ri.gateway.api import Gateway
from p6ri.gateway.line import LineWebhook
from p6ri.infrastructure.job_runner import DailyScript
from p6ri.infrastructure import wsgi
from p6ri.infrastructure.webhook_server import PATH, create_server
from p6ri.presentation import contact_page
from p6ri.intelligence.consensus import ConsensusChooser
from p6ri.orchestration.ask import AskPipeline
from p6ri.orchestration.conversation import ConversationEngine
from p6ri.orchestration.pension_case import PensionCase
from p6ri.orchestration.core import CoreEngine
from p6ri.presentation import calc_server, shell, studio
from p6ri.presentation.line import LineBot

BANGKOK = timezone(timedelta(hours=7))  # Thailand has no daylight saving time
DATABASE_FILE = Path("data") / "state" / "p6ri.db"
KNOWLEDGE_FILE = Path("data") / "knowledge" / "knowledge.db"
AUDIO_FOLDER = Path("data") / "audio"


def open_knowledge(path: str, preview: bool = False):
    """A knowledge database (.db) or the POC export (.json)."""
    if path.endswith(".db"):
        return KnowledgeRepository(KnowledgeBase(Path(path)), preview)
    return PocFileRepository(path)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CALC_PORT = 8770
PSEUDONYM_VARIABLE = "LINE_PSEUDONYM_KEY"


class BangkokClock:
    def today(self) -> date:
        return datetime.now(BANGKOK).date()


def demo_repository() -> InMemoryFaqRepository:
    condition = Condition("demo_group", ("a",), "คุณอยู่กลุ่มตัวอย่างใด (a หรือ b)")
    faqs = [
        synthetic_faq("DEMO-001"),
        synthetic_faq("DEMO-002", answer="ข้อความตัวอย่างที่สอง"),
        synthetic_faq("DEMO-COND", conditions=(condition,)),
        synthetic_faq("DEMO-DRAFT", status="draft"),
        synthetic_faq("DEMO-SUSPENDED", status="suspended"),
        synthetic_faq("DEMO-EXPIRED", effective_to=date(2020, 12, 31)),
    ]
    entries = [
        SearchEntry("DEMO-001", "การจองห้องประชุมตัวอย่างทำอย่างไร", ("จองห้องประชุม",)),
        SearchEntry("DEMO-002", "บัตรจอดรถตัวอย่างขอได้ที่ไหน", ("ขอบัตรจอดรถ",)),
        SearchEntry("DEMO-COND", "ยืมอุปกรณ์ตัวอย่างได้ไหม", ("ยืมอุปกรณ์",)),
    ]
    return InMemoryFaqRepository(faqs, entries)


def menu_sections(root: Path) -> dict:
    """What each button of the channel's menu shows (config/menu.json); none when the file is not there."""
    path = root / "config" / "menu.json"
    return json.loads(path.read_text(encoding="utf-8"))["sections"] if path.is_file() else {}


def member_versions(root: Path) -> list:
    """Pairs [FAQ for members, the same question for non-members] (config/menu.json); none when not there."""
    path = root / "config" / "menu.json"
    found = json.loads(path.read_text(encoding="utf-8")).get("member_versions", {}) if path.is_file() else {}
    return found.get("pairs", [])


def contact_text(root: Path) -> str:
    """What the bot says when asked for a person: the details of config/contact.json, else the setting's own text."""
    try:
        data = json.loads((root / "config" / "contact.json").read_text(encoding="utf-8"))
        return contact_page.as_text(data) or DEFAULTS["communication.contact"]
    except (OSError, ValueError, AttributeError):
        return DEFAULTS["communication.contact"]


def not_covered_topics(root: Path) -> list:
    """Subjects the bot must say it cannot answer (config/not_covered.json); none when the file is not there."""
    path = root / "config" / "not_covered.json"
    return json.loads(path.read_text(encoding="utf-8"))["topics"] if path.is_file() else []


def pension_case(root: Path, today: date, preview: bool) -> PensionCase | None:
    """"Will I get a pension?" (config/eligibility_rules.json). Unapproved rules work in test mode only."""
    path = root / "config" / "eligibility_rules.json"
    if not path.is_file():
        return None
    rules = json.loads(path.read_text(encoding="utf-8"))
    approved = bool(rules["approved_by"] and rules["approved_on"] and rules["valid_until"]
                    and today.isoformat() <= rules["valid_until"])
    return PensionCase(rules, approved) if approved or preview else None


def build_gateway(faqs: FaqRepository | None = None, clock: Clock | None = None,
                  preview: bool = False, chooser: Chooser | None = None,
                  gaps: GapLog | None = None,
                  config_store: ConfigStore | None = None,
                  sessions: SessionStore | None = None,
                  chooser_for=None, audio=None, questions=None, resources=(),
                  editor=None, staff=None, insight=None, documents=None, daily=None, meaning=None) -> Gateway:
    """faqs must also provide entries() and topics() (the search catalog)."""
    repository = faqs or demo_repository()
    clock = clock or BangkokClock()
    answer = AnswerEngine(repository, clock, preview)
    # A wide shortlist: an external helper can only pick what it is shown, and the questions offered
    # to tap are filled from it.
    retrieval = RetrievalEngine(repository, limit=15, meaning=meaning)
    settings = ConfigService(config_store or InMemoryConfigStore(), ai_policy().models)
    ask = AskPipeline(retrieval, answer, chooser=chooser, chooser_for=chooser_for)
    conversation = ConversationEngine(ask, answer, repository, sessions or InMemorySessions(),
                                      clock, gaps or InMemoryGaps(), contact_text(PROJECT_ROOT),
                                      questions, menu_sections(PROJECT_ROOT), not_covered_topics(PROJECT_ROOT),
                                      pension_case(PROJECT_ROOT, clock.today(), preview),
                                      member_versions(PROJECT_ROOT))
    engines = [answer, retrieval, CalculatorEngine(load_rules(PROJECT_ROOT)), ask, conversation, ThemeEngine(settings),
               ConfigEngine(settings, load_defaults()["profiles"]), VoiceEngine(audio),
               ResourceEngine(resources)]
    if editor:
        engines.append(StudioEngine(editor, documents))
    if staff:
        engines.append(StaffEngine(staff))
    if editor and insight:
        engines.append(InsightEngine(insight, editor))
    if daily:  # (JobRuns, JobRunner): the daily round, set and started by the system administrator
        engines.append(DailyEngine(*daily))
    return Gateway(CoreEngine(engines, settings.snapshot))


def daily_round(root: Path, database: Database):
    """The record of rounds and the thing that runs one."""
    return SqliteJobRuns(database), DailyScript(root)


def keep_daily_timer(gateway: Gateway, every: float = 30.0) -> threading.Event:
    """Ask every half minute whether a round is due; the engine decides (setting, time, once a day)."""
    stop = threading.Event()

    def loop() -> None:
        while not stop.wait(every):
            try:
                gateway.execute("daily.tick", {}, role=SYSTEM_ADMIN)
            except Exception:  # the timer must never take the bot down
                logging.getLogger(__name__).exception("daily timer")

    threading.Thread(target=loop, daemon=True, name="daily-timer").start()
    return stop


def build_chooser(models: str, api_key: str, ledger: BudgetLedger,
                  timeout: float = 6.0, parallel: bool = True) -> Chooser:
    """One approved model, or "first,second" to require that two models agree."""
    policy = ai_policy()
    choosers = [OpenRouterChooser(api_key, policy.approved(m), ledger, timeout=timeout)
                for m in models.split(",")]
    if len(choosers) > 2:
        raise ValueError("use one or two models")
    return choosers[0] if len(choosers) == 1 else ConsensusChooser(*choosers, parallel=parallel)


def build_line_bot(root: Path, gateway: Gateway, config=None, reply=None,
                   database: Database | None = None, audio_url: str = "",
                   identities=None) -> LineBot:
    """With a database the pseudonym key must be stable, so sessions survive a restart."""
    config = config or load_line_config(root)
    inbox = SqliteInbox(database) if database else InMemoryInbox()
    key = pseudonym_key(root) if database else secrets.token_bytes(32)
    webhook = LineWebhook(config.channel_secret.encode(), key, inbox)
    settings = ConfigService(SqliteConfigStore(database), ai_policy().models) if database else None
    return LineBot(webhook, gateway, reply or LineClient(config.access_token).reply,
                   config.tester_ids, inbox if database else None,
                   SqliteOutbox(database) if database else None, audio_url, identities,
                   SqliteGuests(database) if database else None,
                   (lambda: bool(settings.snapshot()[1]["line.open_to_all"])) if settings else lambda: False)


def pseudonym_key(root: Path) -> bytes:
    """Kept in .env, apart from the database that holds the pseudonyms."""
    value = load_settings(root).get(PSEUDONYM_VARIABLE, "")
    if not value:
        value = secrets.token_hex(32)
        env_file = root / ".env"
        previous = env_file.read_text(encoding="utf-8-sig") if env_file.is_file() else ""
        separator = "" if not previous or previous.endswith("\n") else "\n"
        env_file.write_text(f"{previous}{separator}{PSEUDONYM_VARIABLE}={value}\n",
                            encoding="utf-8", newline="\n")
    return bytes.fromhex(value)


def load_defaults(root: Path = PROJECT_ROOT) -> dict:
    """Defaults in Git: the approved model registry and the profiles."""
    return json.loads((root / "config" / "defaults.json").read_text("utf-8"))


def ai_policy(root: Path = PROJECT_ROOT):
    return parse_ai_policy(load_defaults(root))


def budget_ledger(database: Database, clock: Clock | None = None) -> SqliteBudgetLedger:
    settings = ConfigService(SqliteConfigStore(database), ai_policy().models)
    return SqliteBudgetLedger(database, clock or BangkokClock(),
                              lambda: settings.snapshot()[1]["ai.monthly_budget_usd"])


def configured_choosers(root: Path, ledger: BudgetLedger, parallel: bool = True):
    """Build the chooser for the models named in the configuration, once per choice."""
    cache: dict[tuple[str, ...], Chooser] = {}

    def chooser_for(models: tuple[str, ...]) -> Chooser:
        if models not in cache:
            cache[models] = build_chooser(",".join(models), load_api_key(root), ledger, parallel=parallel)
        return cache[models]

    return chooser_for


def resource_collectors(root: Path, database: Database, worker=None) -> list:
    """What the control centre reads on this computer."""
    def billed() -> float:
        return billed_this_month(load_api_key(root))

    voice = ConfigService(SqliteConfigStore(database), ai_policy().models).snapshot()[1]["voice.name"]
    return [Host(root), Stores(root / DATABASE_FILE, root / KNOWLEDGE_FILE),
            AiSpend(budget_ledger(database, BangkokClock()), billed),
            VoiceModels(root / "data" / "voice" / "vachana", voice, worker),
            Backups(root / KNOWLEDGE_FILE.parent / "backups"),
            NotConnected("RES-05", "อุโมงค์และ LINE", "ยังไม่มีตัวเก็บค่า"),
            NotConnected("RES-07", "โควตา Cloudflare", "ยังไม่ได้เชื่อมต่อบัญชี")]


def cloud_speech(root: Path):
    """The engine for a cloud voice, with a monthly character limit below the free allowance.

    Built when first needed: without GOOGLE_TTS_API_KEY it raises, and the answer simply stays text."""
    def build(voice: str) -> GoogleSpeech:
        return GoogleSpeech(load_google_key(root), CLOUD_VOICES[voice],
                            Usage(root / "data" / "voice" / "google_usage.json", GOOGLE_MONTHLY_LIMIT))
    return build


def live_speech(root: Path) -> VoiceSpeech:
    """Speech made while answering: the voice environment's process (if installed) for local voices, Google for cloud ones."""
    python = next((p for p in (root / ".venv-voice" / "Scripts" / "python.exe",
                               root / ".venv-voice" / "bin" / "python") if p.is_file()), None)
    local = None if python is None else WorkerSpeech(
        [str(python), "-X", "utf8", str(root / "scripts" / "speech_worker.py"),
         str(root / "data" / "voice" / "vachana"), str(root / "data" / "voice" / "clips")])
    return VoiceSpeech(local, cloud_speech(root))


def meaning_search(root: Path, catalog) -> WorkerMeaning | None:
    """Search by meaning, where its environment and model are installed. Starts nothing until it is used."""
    python = next((p for p in (root / ".venv-embed" / "Scripts" / "python.exe",
                               root / ".venv-embed" / "bin" / "python") if p.is_file()), None)
    model = root / "models" / "multilingual-e5-small"
    if python is None or not (model / "tokenizer.json").is_file():
        return None
    return WorkerMeaning([str(python), "-X", "utf8", str(root / "scripts" / "meaning_worker.py"), str(model)], catalog)


def warm_up(speech: VoiceSpeech, voice: str) -> None:
    """Load the voice model before the first question, so that it does not wait for it."""
    if is_cloud(voice):
        return  # nothing to load


    def run() -> None:
        with tempfile.TemporaryDirectory() as folder:
            try:
                speech.synthesize("สวัสดี", voice, Path(folder) / "warm.m4a")
            except (RuntimeError, ValueError, OSError) as error:
                logging.getLogger(__name__).warning("voice not ready: %s", error)

    threading.Thread(target=run, daemon=True).start()


def line_runtime(root: Path, knowledge_file: str, url: str = "", threads: bool = True) -> dict:
    """Everything the LINE bot needs, apart from the server that listens.

    threads=False is for a host that allows none: the two AI models are asked one after the other,
    and there is no daily timer and no search by meaning (both need threads).
    """
    database = Database(root / DATABASE_FILE)
    clock = BangkokClock()
    speech = live_speech(root)
    audio = (AudioCatalog(Path(knowledge_file), root / AUDIO_FOLDER, speech)
             if knowledge_file.endswith(".db") else None)
    questions = SqliteQuestions(database, clock)
    knowledge = open_knowledge(knowledge_file, preview=True)
    meaning = meaning_search(root, knowledge) if threads else None
    if meaning and ConfigService(SqliteConfigStore(database), ai_policy().models).snapshot()[1]["retrieval.meaning"]:
        meaning.prepare()  # build the index before the first question
    gateway = build_gateway(
        knowledge, clock, preview=True, meaning=meaning,
        config_store=SqliteConfigStore(database), sessions=SqliteSessions(database, clock),
        gaps=SqliteGaps(database, clock),
        chooser_for=configured_choosers(root, budget_ledger(database, clock), parallel=threads), audio=audio,
        questions=questions, daily=daily_round(root, database))
    if threads:
        keep_daily_timer(gateway)
    return {"bot": build_line_bot(root, gateway, database=database, audio_url=url, identities=questions),
            "database": database, "speech": speech, "audio": audio.read if audio else None,
            "pages": {"/contact": lambda: contact_page.load(PROJECT_ROOT / "config" / "contact.json")}}


def serve_line(args: list[str]) -> None:
    """--line FILE [--public-url URL]: answer listed testers from this computer.

    AI and voice follow the configuration; audio needs the public address of this server.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    root = Path.cwd()
    url = args[args.index("--public-url") + 1] if "--public-url" in args[:-1] else ""
    runtime = line_runtime(root, args[0], url)
    bot, database, speech = runtime["bot"], runtime["database"], runtime["speech"]
    server = create_server(bot.receive, bot.process, audio=runtime["audio"], pages=runtime["pages"])
    if speech:
        settings = ConfigService(SqliteConfigStore(database), ai_policy().models)
        warm_up(speech, settings.snapshot()[1]["voice.name"])
    for message in SqliteInbox(database).recover():  # received but not answered before a stop
        server.pending.put_nowait(message)
    print(f"รับ webhook ที่ http://127.0.0.1:{server.server_port}{PATH}  (Ctrl+C เพื่อหยุด)")
    server.serve_forever()


def web_app(root: Path, threads: bool = False):
    """The LINE bot and the calculator as one WSGI application, for a web host (PythonAnywhere).

    The host's public address comes from P6RI_PUBLIC_URL (in .env); without it answers stay text only.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    root = Path(root)
    runtime = line_runtime(root, str(root / KNOWLEDGE_FILE),
                           load_settings(root).get("P6RI_PUBLIC_URL", ""), threads)
    bot = runtime["bot"]
    for message in SqliteInbox(runtime["database"]).recover():
        bot.process(message)
    calculator = calc_server.CalcApi(
        Gateway(CoreEngine([CalculatorEngine(load_rules(PROJECT_ROOT))])),
        PROJECT_ROOT / "web" / "dist-calc", team_code(root / "data" / "calc" / "trial_code.txt"))
    return wsgi.line_app(bot.receive, bot.process, calc_server.wsgi_app(calculator),
                         audio=runtime["audio"], pages=runtime["pages"])


def team_code(path: Path) -> str:
    """The code that opens trial mode: made once, kept in a file that Git ignores."""
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(9), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


def serve_calculator(args: list[str]) -> None:
    """--calc [--port N] [--no-browser]: the benefit calculator web app, on this computer only."""
    port = int(args[args.index("--port") + 1]) if "--port" in args[:-1] else CALC_PORT
    code = team_code(Path.cwd() / "data" / "calc" / "trial_code.txt")
    gateway = Gateway(CoreEngine([CalculatorEngine(load_rules(PROJECT_ROOT))]))
    server = calc_server.create_server(gateway, port, PROJECT_ROOT / "web" / "dist-calc", code)
    url = f"http://127.0.0.1:{port}/"
    print(f"เครื่องคำนวณ: {url}")
    print(f"โหมดทดลองของทีมงาน: {url}#/?team={code}")
    if "--no-browser" not in args:
        webbrowser.open(f"{url}#/?team={code}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


def serve_studio(args: list[str]) -> None:
    """--studio [FILE.db] [--no-browser]: the staff's FAQ screen, on this computer only."""
    files = [a for a in args if a.endswith(".db")]
    path = Path(files[0]) if files else Path.cwd() / KNOWLEDGE_FILE
    database = Database(Path.cwd() / DATABASE_FILE)
    store = SqliteConfigStore(database)
    settings = ConfigService(store, ai_policy().models).snapshot()[1]
    dist = PROJECT_ROOT / "web" / "dist"
    url = f"http://127.0.0.1:{settings['studio.port']}/" + ("app/" if (dist / "index.html").is_file() else "")
    base = KnowledgeBase(path)
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, config_store=store,
                            editor=base, staff=SqliteStaff(database),
                            insight=SqliteQuestions(database, BangkokClock()),
                            documents=DocumentFiles(Path.cwd() / "data" / "documents"),
                            daily=daily_round(Path.cwd(), database))
    try:
        server = studio.create_server(gateway, settings["studio.port"], static=dist,
                                      title=settings["studio.title"])
    except OSError:  # already running: just open it
        webbrowser.open(url)
        return
    base.backup("studio-start")
    print(f"หน้าจัดการ FAQ: {url}\nปิดหน้าต่างนี้เมื่อเลิกใช้")
    if "--no-browser" not in args:
        webbrowser.open(url)
    server.serve_forever()


def main(argv: list[str] | None = None) -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    args = list(sys.argv[1:] if argv is None else argv)
    # The admin console is a local shell: whoever can run it on the server is the operator.
    # This is not a login; a network admin UI must authenticate before granting the role.
    if args[:1] == ["--admin"]:
        database = Database(Path.cwd() / DATABASE_FILE)
        gateway = build_gateway(config_store=SqliteConfigStore(database),
                                resources=resource_collectors(Path.cwd(), database),
                                daily=daily_round(Path.cwd(), database))
        print("P6-RI admin shell: config.list | config.preview k=v | config.set k=v | "
              "config.profile name=standard | config.rollback | theme.publish name=navy | "
              "resource.show [group=RES-03] | daily.status | daily.run | config.set daily.time=06:00 daily.enabled=true")
        shell.run(gateway, sys.stdin, sys.stdout, role=SYSTEM_ADMIN)
        return
    if args[:1] == ["--calc"]:
        serve_calculator(args[1:])
        return
    if args[:1] == ["--studio"]:
        serve_studio(args[1:])
        return
    if args[:1] == ["--line"]:
        serve_line(args[1:])
        return
    if args[:1] == ["--poc"]:
        chooser = None
        if args[2:3] == ["--ai"]:  # --poc FILE --ai MODEL[,MODEL] (spends OpenRouter credit)
            ledger = budget_ledger(Database(Path.cwd() / DATABASE_FILE))
            chooser = build_chooser(args[3], load_api_key(Path.cwd()), ledger)
        gateway = build_gateway(open_knowledge(args[1], preview=True), preview=True,
                                chooser=chooser)
        print("P6-RI POC shell: เนื้อหายังไม่รับรอง พิมพ์คำถามได้เลย | เริ่มใหม่ | exit")
    else:
        gateway = build_gateway()
        print("P6-RI dev shell (ข้อมูลสมมติ) พิมพ์ เช่น: จองห้องประชุมยังไง | core.commands | exit")
    shell.run(gateway, sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
