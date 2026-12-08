"""Which external models may be called, at what price, and the monthly spending cap."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

HARD_CAP_USD = 10.0  # approved ceiling; configuration cannot exceed it


@dataclass(frozen=True)
class ModelSpec:
    id: str
    input_usd_per_m: float
    output_usd_per_m: float
    providers: tuple[str, ...] = ()  # allowlist; empty until the agency names providers

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input_usd_per_m
                + output_tokens * self.output_usd_per_m) / 1_000_000


@dataclass(frozen=True)
class AiPolicy:
    monthly_budget_usd: float
    models: Mapping[str, ModelSpec]  # enabled models only

    def approved(self, model_id: str) -> ModelSpec:
        if model_id not in self.models:
            raise ValueError(f"model is not in the approved registry: {model_id}")
        return self.models[model_id]


def parse_ai_policy(config: Mapping) -> AiPolicy:
    ai = config["ai"]
    budget = float(ai["monthly_budget_usd"])
    if not 0 <= budget <= HARD_CAP_USD:
        raise ValueError("monthly budget must be between 0 and the approved cap")
    models = {}
    for entry in ai["models"]:
        if entry.get("enabled") is not True:
            continue
        spec = ModelSpec(entry["id"], float(entry["input_usd_per_m"]),
                         float(entry["output_usd_per_m"]), tuple(entry.get("providers", ())))
        if spec.input_usd_per_m <= 0 or spec.output_usd_per_m <= 0:
            raise ValueError(f"price unknown, refusing to call: {spec.id}")
        models[spec.id] = spec
    return AiPolicy(budget, models)
