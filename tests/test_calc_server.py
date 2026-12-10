"""The calculator's server: closed without the team's code, trial answers carry the warning, nothing outside the build is served."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from p6ri.adapters.benefit_rules import load_rules
from p6ri.application.engines.calculator import TRIAL_WARNING, CalculatorEngine
from p6ri.composition import team_code
from p6ri.gateway.api import Gateway
from p6ri.orchestration.core import CoreEngine
from p6ri.presentation.calc_server import create_server

ROOT = Path(__file__).resolve().parents[1]
INPUTS = {"rule": "CAL-02", "inputs": {"last_salary": "30000", "years": "20"}}


@pytest.fixture
def site(tmp_path):
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "index.html").write_text("<p>app</p>", encoding="utf-8")
    (tmp_path / "secret.html").write_text("no", encoding="utf-8")
    gateway = Gateway(CoreEngine([CalculatorEngine(load_rules(ROOT))]))
    server = create_server(gateway, 0, tmp_path / "dist", "team-code")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def post(site, path, body, kind="application/json"):
    request = urllib.request.Request(site + path, json.dumps(body).encode(), {"Content-Type": kind})
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def test_without_the_code_every_calculator_is_closed(site):
    listed = post(site, "/api/calculators", {})
    assert len(listed["rules"]) == 6 and not listed["trial"] and not any(r["open"] for r in listed["rules"])
    for code in ("", "wrong", 5):
        assert post(site, "/api/compute", {**INPUTS, "code": code})["code"] == "calculator_not_approved"


def test_with_the_code_a_trial_answer_comes_with_its_working_law_and_warning(site):
    assert all(r["open"] and not r["approved"] for r in post(site, "/api/calculators", {"code": "team-code"})["rules"])
    done = post(site, "/api/compute", {**INPUTS, "code": "team-code"})
    assert done["code"] == "calculated" and done["result"]["amount"] == "600000" and done["warning"] == TRIAL_WARNING
    assert done["quote"].startswith("มาตรา ๖๒") and done["url"].startswith("https://") and done["steps"]


def test_bad_requests_are_refused_and_only_the_built_files_are_served(site):
    for body in ({"rule": "CAL-02", "inputs": ["x"]}, {"rule": "CAL-02", "inputs": {"years": "9" * 41}}):
        with pytest.raises(urllib.error.HTTPError):
            post(site, "/api/compute", body)
    with pytest.raises(urllib.error.HTTPError):
        post(site, "/api/compute", INPUTS, kind="text/plain")
    with urllib.request.urlopen(site + "/", timeout=5) as page:
        assert b"app" in page.read() and "default-src 'self'" in page.headers["Content-Security-Policy"]
    for path in ("/../secret.html", "/%2e%2e/secret.html", "/nothing.js"):
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(site + path, timeout=5)


def test_the_team_code_is_made_once(tmp_path):
    first = team_code(tmp_path / "calc" / "code.txt")
    assert len(first) >= 10 and team_code(tmp_path / "calc" / "code.txt") == first
