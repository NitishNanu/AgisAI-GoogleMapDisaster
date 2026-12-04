"""
AegisAI / RescueNet AI — Emergency Named Entity Extractor (Level 3).

Extracts key operational emergency entities from unstructured text:
- LOCATION / ROAD / LANDMARK
- CASUALTIES / INJURIES / TRAPPED
- DISASTER_TYPE
- INFRASTRUCTURE / UTILITIES
- TIME / FRESHNESS
"""

import re
from typing import Any

LOCATION_PATTERNS = [
    r"(?:near|at|around|close to|on|along|by|in)\s+([A-Z0-9][a-zA-Z0-9\s\.\,\-]+?(?:Street|St|Road|Rd|Avenue|Ave|Boulevard|Blvd|Sector\s+\d+|Zone\s+[A-Z\d]+|Highway|Bridge|Square|Park|Hospital|Station|Center))",
    r"(?:Sector\s+\d+|Zone\s+[A-Z\d]+|Block\s+[A-Z\d]+)",
    r"(?:Downtown|Uptown|Midtown|North\s+Side|South\s+District|West\s+End|East\s+Bay)",
]

CASUALTY_PATTERNS = [
    r"(\d+)\s+(?:people|persons|victims|casualties|citizens|civilians)\s+(?:trapped|injured|dead|hurt|buried|stranded)",
    r"(?:trapped|injured|buried|stranded)\s+(\d+)\s+(?:people|persons|victims)",
    r"(?:multiple|several)\s+(?:casualties|people\s+trapped|victims)",
]

INFRASTRUCTURE_PATTERNS = [
    r"(?:hospital|bridge|power\s+station|water\s+plant|communication\s+tower|school|freeway|subway|tunnel|warehouse)",
]


BLOCKED_ROAD_PATTERNS = [
    r"([A-Z0-9][a-zA-Z0-9\s\.\-]+?(?:Street|St|Road|Rd|Avenue|Ave|Boulevard|Blvd|Highway|Bridge|Flyover|Corridor|Gate|Sector\s+\d+|Zone\s+[A-Z\d]+))\s+(?:is\s+|are\s+|has\s+been\s+)?(?:blocked|closed|jammed|submerged|flooded|cut\s+off|impassable|collapsed)",
    r"(?:blocked|closed|impassable|submerged)\s+(?:at|on|near)?\s*([A-Z0-9][a-zA-Z0-9\s\.\-]+?(?:Street|St|Road|Rd|Avenue|Ave|Boulevard|Blvd|Highway|Bridge|Flyover|Corridor|Gate|Sector\s+\d+|Zone\s+[A-Z\d]+))",
]

HAZARD_KEYWORD_MAP: dict[str, list[str]] = {
    "FIRE": ["fire", "blaze", "heavy smoke", "flames", "burning"],
    "FLOOD": ["flood", "flooding", "submerged", "underwater", "water level rising", "waterlogging"],
    "BUILDING_COLLAPSE": ["collapse", "collapsed", "debris", "rubble", "roof fell", "wall fell"],
    "CHEMICAL": ["chemical", "toxic", "acid", "hazmat", "contamination"],
    "GAS_LEAK": ["gas leak", "gas smell", "fumes", "cylinder leak", "lpg"],
}

VEHICLE_KEYWORD_MAP: dict[str, list[str]] = {
    "AMBULANCE": ["ambulance", "paramedic", "stretcher", "injured", "bleeding", "medical", "icu", "critical"],
    "FIRE_TRUCK": ["fire truck", "fire engine", "firefighter", "extinguish", "flames", "blaze"],
    "BOAT": ["boat", "rescue boat", "raft", "water rescue", "stranded in water"],
    "HAZMAT_UNIT": ["hazmat", "chemical", "toxic", "gas leak", "decon"],
}


class EmergencyEntityExtractor:
    """
    Rule-based and heuristic NER system for emergency dispatches.
    """

    @staticmethod
    def extract_entities(text: str) -> dict[str, Any]:
        """
        Extracts structured entities from emergency report string.
        """
        if not text:
            return {
                "locations": [],
                "estimated_casualties": 0,
                "trapped_count": 0,
                "infrastructure_affected": [],
                "severity_signals": [],
                "hazards": [],
                "blocked_roads": [],
                "requested_vehicles": [],
                "extraction_confidence": 0.0,
            }

        locations = []
        for pattern in LOCATION_PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for m in matches:
                cleaned = m.strip(" .,-") if isinstance(m, str) else m
                if cleaned and len(cleaned) > 2 and cleaned not in locations:
                    locations.append(cleaned)

        casualties = 0
        trapped = 0
        for pattern in CASUALTY_PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for m in matches:
                if isinstance(m, str) and m.isdigit():
                    casualties += int(m)
                    trapped += int(m)

        infrastructure: list[str] = []
        for pattern in INFRASTRUCTURE_PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for m in matches:
                if m.lower() not in [item.lower() for item in infrastructure]:
                    infrastructure.append(m.capitalize())

        # Detect severity signals
        severity_signals = []
        lower = text.lower()
        if any(w in lower for w in ["submerged", "underwater", "flooding", "water level rising"]):
            severity_signals.append("WATER_INUNDATION")
        if any(w in lower for w in ["fire", "blaze", "heavy smoke", "flames"]):
            severity_signals.append("ACTIVE_FIRE")
        if any(w in lower for w in ["collapsed", "debris", "roof fell", "rubble"]):
            severity_signals.append("STRUCTURAL_COLLAPSE")
        if any(w in lower for w in ["trapped", "screaming", "cannot escape"]):
            severity_signals.append("IMMINENT_HUMAN_PERIL")

        # Extract hazards, blocked roads, and requested vehicles
        hazards: list[str] = [
            hz for hz, words in HAZARD_KEYWORD_MAP.items() if any(w in lower for w in words)
        ]

        blocked_roads: list[str] = []
        for pattern in BLOCKED_ROAD_PATTERNS:
            for match in re.findall(pattern, text, re.IGNORECASE):
                road_name = (match if isinstance(match, str) else match[0]).strip(" .,-")
                if road_name and len(road_name) > 2 and road_name not in blocked_roads:
                    blocked_roads.append(road_name)
        if not blocked_roads and any(w in lower for w in ["road blocked", "street blocked", "bridge blocked", "access blocked", "road closed"]):
            for loc in locations:
                if loc not in blocked_roads:
                    blocked_roads.append(loc)

        requested_vehicles: list[str] = [
            veh for veh, words in VEHICLE_KEYWORD_MAP.items() if any(w in lower for w in words)
        ]

        signal_hits = (
            (1 if locations else 0)
            + (1 if trapped > 0 else 0)
            + (1 if hazards else 0)
            + (1 if blocked_roads else 0)
            + (1 if requested_vehicles else 0)
            + (1 if severity_signals else 0)
        )
        extraction_confidence = round(min(1.0, 0.25 + signal_hits * 0.15), 2) if signal_hits > 0 else 0.2

        return {
            "locations": locations,
            "estimated_casualties": casualties,
            "trapped_count": trapped,
            "infrastructure_affected": infrastructure,
            "severity_signals": severity_signals,
            "hazards": hazards,
            "blocked_roads": blocked_roads,
            "requested_vehicles": requested_vehicles,
            "extraction_confidence": extraction_confidence,
        }

    @staticmethod
    def reconcile_with_structured(
        extraction: dict[str, Any],
        *,
        update_type: str,
        severity_report: str | None = None,
        people_affected_estimate: int | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """
        Reconcile NLP entities with explicit structured fields from the payload.
        Structured user fields take precedence; conflicts are recorded for logging.
        """
        reconciled = dict(extraction or {})
        conflicts: list[dict[str, Any]] = []

        nlp_trapped = int(reconciled.get("trapped_count") or 0)
        nlp_casualties = int(reconciled.get("estimated_casualties") or 0)

        if people_affected_estimate is not None:
            max_nlp_count = max(nlp_trapped, nlp_casualties)
            if max_nlp_count > people_affected_estimate:
                conflicts.append({
                    "field": "people_affected_estimate",
                    "structured_value": people_affected_estimate,
                    "nlp_value": max_nlp_count,
                    "resolution": "preferred_structured",
                })
                reconciled["trapped_count"] = min(nlp_trapped, people_affected_estimate)
                reconciled["estimated_casualties"] = min(nlp_casualties, people_affected_estimate)

        if update_type == "ALL_CLEAR" and (reconciled.get("hazards") or nlp_trapped > 0):
            conflicts.append({
                "field": "update_type",
                "structured_value": update_type,
                "nlp_value": reconciled.get("hazards") or ["IMMINENT_HUMAN_PERIL"],
                "resolution": "preferred_structured",
            })

        if severity_report == "LOW" and (nlp_trapped >= 3 or "IMMINENT_HUMAN_PERIL" in (reconciled.get("severity_signals") or [])):
            conflicts.append({
                "field": "severity_report",
                "structured_value": severity_report,
                "nlp_value": "HIGH/CRITICAL_SIGNAL",
                "resolution": "preferred_structured",
            })

        reconciled["conflicts"] = conflicts
        return reconciled, conflicts


emergency_entity_extractor = EmergencyEntityExtractor()
