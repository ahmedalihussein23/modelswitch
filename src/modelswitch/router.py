"""Rule-based model selection using caller-provided catalog evidence."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


class CatalogError(ValueError):
    pass


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def load_catalog(path: str | Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"cannot load model catalog: {exc}") from exc
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list):
        raise CatalogError("catalog must contain a models array")
    names: set[str] = set()
    for model in models:
        if not isinstance(model, dict) or not isinstance(model.get("id"), str) or not model["id"].strip():
            raise CatalogError("every model needs a non-empty id")
        if model["id"] in names:
            raise CatalogError(f"duplicate model id: {model['id']}")
        names.add(model["id"])
        if not isinstance(model.get("capabilities"), list) or not all(isinstance(x, str) for x in model["capabilities"]):
            raise CatalogError(f"model {model['id']} needs a string capabilities array")
        for field in ("context_tokens", "input_usd_per_million", "output_usd_per_million", "latency_ms", "quality_score"):
            value = model.get(field)
            if value is not None and (not _is_number(value) or value < 0):
                raise CatalogError(f"model {model['id']} has invalid {field}")
        if model.get("context_tokens") is not None and (not isinstance(model["context_tokens"], int) or isinstance(model["context_tokens"], bool)):
            raise CatalogError(f"model {model['id']} context_tokens must be an integer")
        if model.get("quality_score") is not None and model["quality_score"] > 100:
            raise CatalogError(f"model {model['id']} quality_score must be between 0 and 100")
        if model.get("local") is not None and not isinstance(model["local"], bool):
            raise CatalogError(f"model {model['id']} local must be boolean")
    return models


def _estimate_cost(model: dict[str, Any], input_tokens: int, output_tokens: int) -> float | None:
    in_price, out_price = model.get("input_usd_per_million"), model.get("output_usd_per_million")
    if in_price is None or out_price is None:
        return None
    return (input_tokens * in_price + output_tokens * out_price) / 1_000_000


def route(catalog: list[dict[str, Any]], request: dict[str, Any]) -> dict[str, Any]:
    required = request.get("capabilities", [])
    if not isinstance(required, list) or not all(isinstance(x, str) for x in required):
        raise ValueError("capabilities must be a list of strings")
    input_tokens = request.get("expected_input_tokens", 0)
    output_tokens = request.get("expected_output_tokens", 0)
    for name, value in (("expected_input_tokens", input_tokens), ("expected_output_tokens", output_tokens)):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    max_context = request.get("minimum_context_tokens", input_tokens + output_tokens)
    max_cost = request.get("max_estimated_cost_usd")
    max_latency = request.get("max_latency_ms")
    min_quality = request.get("min_quality_score")
    for name, value in (("minimum_context_tokens", max_context), ("max_latency_ms", max_latency),
                        ("max_estimated_cost_usd", max_cost), ("min_quality_score", min_quality)):
        if value is not None and (not _is_number(value) or value < 0):
            raise ValueError(f"{name} must be a non-negative number")
    if min_quality is not None and min_quality > 100:
        raise ValueError("min_quality_score must be at most 100")
    weights = request.get("weights", {"cost": 0.5, "latency": 0.3, "quality": 0.2})
    if not isinstance(weights, dict) or any(k not in {"cost", "latency", "quality"} or not _is_number(v) or v < 0 for k, v in weights.items()):
        raise ValueError("weights must contain non-negative cost/latency/quality numbers")
    if sum(weights.values()) <= 0:
        raise ValueError("at least one routing weight must be positive")
    weights = {key: value / sum(weights.values()) for key, value in weights.items()}
    prefer_local = request.get("prefer_local", False)
    penalty = request.get("remote_preference_penalty", 0.25)
    if not isinstance(prefer_local, bool):
        raise ValueError("prefer_local must be boolean")
    if not _is_number(penalty) or penalty < 0:
        raise ValueError("remote_preference_penalty must be a non-negative number")
    rejected: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    for model in catalog:
        reasons = []
        if model.get("status", "available") != "available": reasons.append("not_available")
        if not set(required).issubset(set(model.get("capabilities", []))): reasons.append("missing_capability")
        context = model.get("context_tokens")
        if not isinstance(context, int) or context < max_context: reasons.append("context_unknown_or_too_small")
        cost = _estimate_cost(model, input_tokens, output_tokens)
        if max_cost is not None and (cost is None or cost > max_cost): reasons.append("cost_unknown_or_over_budget")
        latency = model.get("latency_ms")
        if max_latency is not None and (latency is None or latency > max_latency): reasons.append("latency_unknown_or_over_limit")
        quality = model.get("quality_score")
        if min_quality is not None and (quality is None or quality < min_quality): reasons.append("quality_unknown_or_below_minimum")
        if reasons:
            rejected.append({"id": model["id"], "reasons": reasons})
        else:
            candidates.append({"model": model, "estimated_cost_usd": cost, "latency_ms": latency, "quality_score": quality})
    if not candidates:
        return {"selected": None, "fallback_order": [], "rejected": rejected, "status": "no_eligible_model"}

    def norm(values: list[float | None], value: float | None, reverse: bool = False) -> float:
        known = [x for x in values if x is not None]
        if value is None: return 1.0
        if not known or max(known) == min(known): return 0.0
        score = (value - min(known)) / (max(known) - min(known))
        return 1 - score if reverse else score

    costs = [c["estimated_cost_usd"] for c in candidates]
    latencies = [c["latency_ms"] for c in candidates]
    qualities = [c["quality_score"] for c in candidates]
    for candidate in candidates:
        score = 0.0
        score += weights.get("cost", 0) * norm(costs, candidate["estimated_cost_usd"])
        score += weights.get("latency", 0) * norm(latencies, candidate["latency_ms"])
        score += weights.get("quality", 0) * norm(qualities, candidate["quality_score"], reverse=True)
        if request.get("prefer_local", False) and not candidate["model"].get("local", False):
            score += penalty
        candidate["routing_score"] = round(score, 6)
        candidate["reasons"] = ["capabilities/context/budget/latency/quality constraints passed"]
    candidates.sort(key=lambda c: (c["routing_score"], 0 if (c["model"].get("local", False) and prefer_local) else 1, c["model"]["id"]))
    def public(item: dict[str, Any]) -> dict[str, Any]:
        return {"id": item["model"]["id"], "estimated_cost_usd": item["estimated_cost_usd"],
                "latency_ms": item["latency_ms"], "quality_score": item["quality_score"],
                "routing_score": item["routing_score"], "local": bool(item["model"].get("local", False)),
                "reasons": item["reasons"]}
    return {"selected": public(candidates[0]), "fallback_order": [public(c) for c in candidates[1:]],
            "rejected": rejected, "status": "routed",
            "score_note": "Routing score is a relative ranking over this candidate set, using caller-supplied measurements; it is not model quality or benchmark truth."}
