"""Replay every scenario through the gateway, the same entry point shells use."""

import json
from datetime import date
from pathlib import Path

import pytest

from p6ri.adapters.memory import FixedClock
from p6ri.composition import build_gateway

SCENARIOS = sorted((Path(__file__).parent / "scenarios").glob("*.json"))


def test_scenarios_exist():
    assert SCENARIOS


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_scenario(path):
    scenario = json.loads(path.read_text(encoding="utf-8"))
    gateway = build_gateway(clock=FixedClock(date.fromisoformat(scenario["today"])))
    for number, step in enumerate(scenario["steps"], 1):
        result = gateway.execute(step["command"], step.get("payload"))
        actual = {key: result[key] for key in step["expect"]}
        assert actual == step["expect"], f"step {number}: {step['command']}"
