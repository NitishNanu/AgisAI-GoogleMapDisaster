"""
Tests for External Third-Party Disaster Intelligence Feeds (Weather, USGS Earthquakes, News Wires).
"""

import pytest

from app.modules.ai.nlp.classifier import disaster_nlp_classifier
from app.modules.external_feeds.news_feed import emergency_news_feed
from app.modules.external_feeds.service import feeds_service


def test_configured_sources_list():
    sources = feeds_service.get_configured_sources()
    assert len(sources) >= 3
    source_ids = [s["id"] for s in sources]
    assert "open_meteo" in source_ids
    assert "usgs_seismic" in source_ids
    assert "emergency_news_wire" in source_ids


@pytest.mark.asyncio
async def test_emergency_news_wire_nlp_processing(monkeypatch):
    news_samples = [
        {
            "source": "Local Daily",
            "headline": "Massive fire and explosions at warehouse in Sector 10, multiple units responding",
        },
        {
            "source": "Routine Post",
            "headline": "City park opens new flower exhibition today",
        }
    ]

    # Mock classifier to test the feed processing pipeline deterministically
    def mock_predict(text: str):
        if "fire" in text.lower():
            return {
                "predicted_class": "FIRE",
                "confidence": 0.89,
                "class_probabilities": {"FIRE": 0.89, "OTHER": 0.02},
                "keywords_detected": ["fire", "explosions", "warehouse"],
            }
        return {
            "predicted_class": "OTHER",
            "confidence": 0.94,
            "class_probabilities": {"OTHER": 0.94, "FIRE": 0.01},
            "keywords_detected": ["park", "flower"],
        }

    monkeypatch.setattr(disaster_nlp_classifier, "predict", mock_predict)

    alerts = await emergency_news_feed.parse_news_items(news_samples)
    # Disaster item should be detected, flower exhibition ignored
    assert len(alerts) == 1
    assert alerts[0]["disaster_type"] == "FIRE"
    assert alerts[0]["confidence"] > 0.0
    assert 18.0 <= alerts[0]["latitude"] <= 21.0


@pytest.mark.asyncio
async def test_emergency_news_wire_real_model():
    """
    Test news wire processing with the genuine trained NLP model (unmocked).
    Confirms confidence thresholding and downstream disaster type mapping.
    """
    real_samples = [
        {
            "source": "State Wire",
            "headline": "Massive fire reported at industrial chemical storage in Sector 9, black plumes visible for miles",
        },
        {
            "source": "Civic Wire",
            "headline": "Public park benches repainted for community garden festival",
        },
    ]

    alerts = await emergency_news_feed.parse_news_items(real_samples)
    assert len(alerts) == 1
    assert alerts[0]["disaster_type"] == "FIRE"
    assert alerts[0]["confidence"] >= 0.30
    assert "raw_nlp_class" in alerts[0]
    assert alerts[0]["raw_nlp_class"] == "FIRE"

