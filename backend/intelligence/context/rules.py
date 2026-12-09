"""Contextual suitability rules (CTX-01).

Rules come from rules.json, so thresholds can change without code changes. Each rule that
fires adds a score adjustment and a reason the app can show. Hard rules exclude an attraction:
admission for the whole group above the budget. Soft rules adjust the score:
  - rain: an outdoor attraction whose district forecast shows a high chance of rain on the trip
    dates. The reason names an indoor alternative nearby from the knowledge graph, if any.
  - season: the trip month is outside (penalty) or inside (bonus) the attraction's best months.
    It is skipped when best months are a sample placeholder.
  - family and strenuous: a family trip to a hiking, climbing or rafting attraction.
Weather comes from Express (Open-Meteo) as daily values per district. Without a forecast, as for
trips more than 16 days away, only the seasonal rule speaks for the dates.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from ..ranking.plackett_luce import categories_of

RULES_FILE = Path(__file__).with_name("rules.json")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DEFAULT_GROUP_SIZE = {"Solo": 1, "Couple": 2, "Family": 4, "Friends": 4}


def load_rules(path: Path = RULES_FILE) -> dict:
    return json.loads(path.read_text())


@dataclass
class Assessment:
    exclude: bool = False
    adjustment: float = 0.0
    reasons: list[str] = field(default_factory=list)
    fired: list[str] = field(default_factory=list)
    weather: dict | None = None


def group_size(preferences: dict) -> int:
    return int(preferences.get("groupSize") or DEFAULT_GROUP_SIZE.get(preferences.get("groupType"), 2))


def trip_dates(preferences: dict) -> list[date]:
    start = preferences.get("startDate")
    if not start:
        return []
    first = date.fromisoformat(start)
    return [first + timedelta(days=offset) for offset in range(max(int(preferences.get("tripDays") or 1), 1))]


def weather_summary(days: list[dict] | None, dates: list[date]) -> dict | None:
    """Rain chance and temperature over the trip dates for one district, or None without data."""
    wanted = {day.isoformat() for day in dates}
    rows = [row for row in (days or []) if row.get("date") in wanted]
    probabilities = [round(row["precipitationProbability"]) for row in rows
                     if row.get("precipitationProbability") is not None]
    if not probabilities:
        return None
    temperatures = [row["temperatureMax"] for row in rows if row.get("temperatureMax") is not None]
    return {
        "days": len(rows),
        "maxRainProbability": max(probabilities),
        "meanRainProbability": round(sum(probabilities) / len(probabilities)),
        "rainyDays": sum(1 for p in probabilities if p >= 60),
        "temperatureMax": max(temperatures) if temperatures else None,
        "source": "Open-Meteo",
    }


def _months(months: list[int]) -> str:
    return ", ".join(MONTHS[m - 1] for m in sorted(months))


def assess(preferences: dict, candidate: dict, weather_days: list[dict] | None, kg_context, rules: dict) -> Assessment:
    result = Assessment()
    dates = trip_dates(preferences)

    fee = candidate.get("entryFee")
    size = group_size(preferences)
    if rules["groupBudget"]["hard"] and fee and fee * size > float(preferences.get("budget") or 0):
        result.exclude = True
        result.fired.append("groupBudget")
        result.reasons.append(f"Admission for {size} exceeds your budget")
        return result

    summary = weather_summary(weather_days, dates)
    result.weather = summary
    environment = candidate.get("environment")
    if summary and environment == "Outdoor" and summary["maxRainProbability"] >= rules["rain"]["probability"]:
        result.adjustment -= rules["rain"]["penalty"]
        result.fired.append("rain")
        reason = f"Rain likely ({summary['maxRainProbability']}%) on your dates"
        indoor = (kg_context.indoorAlternatives if kg_context else []) or []
        if indoor:
            reason += f"; indoor option nearby: {indoor[0]['name']} ({round(indoor[0]['minutes'])} min)"
        result.reasons.append(reason)

    months = candidate.get("bestMonths") or (kg_context.bestMonths if kg_context else [])
    sampled = "bestMonths" in (candidate.get("sampleFields") or [])
    if dates and months and not sampled:
        trip_months = {day.month for day in dates}
        if trip_months & set(months):
            result.adjustment += rules["season"]["inBonus"]
            result.fired.append("inSeason")
            result.reasons.append("In season for your dates")
        else:
            result.adjustment -= rules["season"]["outPenalty"]
            result.fired.append("outOfSeason")
            result.reasons.append(f"Best visited in {_months(months)}")

    strenuous = set(rules["familyStrenuous"]["categories"])
    if preferences.get("groupType") == "Family" and categories_of(candidate.get("category") or "") & strenuous:
        result.adjustment -= rules["familyStrenuous"]["penalty"]
        result.fired.append("familyStrenuous")
        result.reasons.append("May be strenuous for young children")
    return result
