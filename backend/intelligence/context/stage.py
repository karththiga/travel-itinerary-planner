"""Context stage of /recommend/rank (CTX-01): rules, knowledge graph, weather and conformal sets.

Runs after relevance (REC-04) and before exposure ranking and diversity (REC-05, REC-06), so
later stages rank context-adjusted scores. Excluded attractions stay in the response, marked
`excluded`, so Express can check that every candidate was answered.
"""

from __future__ import annotations

from dataclasses import replace

from ..kg import graph as kg
from . import rules as context_rules
from .conformal import Conformal


def run(preferences: dict, candidates: list[dict], scored: list, weather: dict[str, list[dict]] | None,
        graph, conformal: Conformal | None, rules: dict, model_source: str):
    by_id = {item["id"]: item for item in candidates}
    dates = context_rules.trip_dates(preferences)
    month = dates[0].month if dates else None
    use_conformal = conformal is not None and model_source == "tabpfn"
    adjusted, contexts = [], {}
    weather_used = False
    for entry in scored:
        candidate = by_id[entry.id]
        kg_context = kg.context(graph, entry.id, month) if graph is not None else None
        days = (weather or {}).get((candidate.get("district") or "").strip())
        assessment = context_rules.assess(preferences, candidate, days, kg_context, rules)
        weather_used |= assessment.weather is not None
        info = {"excluded": assessment.exclude, "reasons": assessment.reasons, "rules": assessment.fired,
                "weather": assessment.weather, "uncertain": None, "predictionSet": None}
        adjustment = assessment.adjustment
        if use_conformal and not assessment.exclude:
            rainy = "rain" in assessment.fired
            members = conformal.predict_set(entry.score, widen=rainy)
            verdict = Conformal.verdict(members)
            info["predictionSet"] = sorted(members)
            info["uncertain"] = verdict == "uncertain"
            if verdict == "unlikely":
                adjustment -= rules["conformal"]["unlikelyPenalty"]
                info["reasons"] = [*info["reasons"], "Unlikely to suit these preferences"]
            elif verdict == "uncertain":
                info["reasons"] = [*info["reasons"], "Uncertain fit"]
        contexts[entry.id] = info
        score = min(max(entry.score + adjustment, 0.0), 1.0)
        adjusted.append(replace(entry, score=round(score, 4), reasons=[*entry.reasons, *assessment.reasons]))
    adjusted.sort(key=lambda item: (-item.score, item.id))
    summary = {
        "weather": "forecast" if weather_used else ("seasonal" if dates else "none"),
        "knowledgeGraph": graph is not None,
        "conformal": {"alpha": conformal.alpha, "model": conformal.version} if use_conformal else None,
        "excluded": sum(1 for info in contexts.values() if info["excluded"]),
    }
    return adjusted, contexts, summary
