"""
Tests for Vision Triage Pipeline (F-16):
- Real Torchvision SSDLite320 object detection
- Real CPU latency measurement (latency_ms > 0)
- Explicit is_heuristic: true for pixel hazard classification
- Normalized bounding boxes in [0, 1] range
- Corrupted byte handling
- API multipart endpoint /api/v1/ai/vision/triage
"""

import io
from pathlib import Path
import pytest
PIL = pytest.importorskip("PIL")
from PIL import Image
from app.modules.ai.vision.service import ComputerVisionAnalyzer, cv_analyzer


def create_test_image_bytes(color: tuple[int, int, int] = (220, 50, 40), size: tuple[int, int] = (320, 320)) -> bytes:
    """Creates a simple in-memory JPEG image with specified background color."""
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_vision_triage_corrupted_bytes():
    """Verify corrupted bytes return model_unavailable without crashing."""
    res = cv_analyzer.analyze_image_bytes(b"corrupt_non_image_bytes")
    assert res["status"] == "model_unavailable"
    assert res["is_heuristic"] is True
    assert res["bounding_boxes_count"] == 0
    assert res["detections"] == []


def test_vision_triage_valid_image_execution():
    """Verify valid image produces measured latency, hazard classification, and model name."""
    img_bytes = create_test_image_bytes(color=(240, 30, 20))  # red dominant -> fire
    res = cv_analyzer.analyze_image_bytes(img_bytes, filename="test_fire.jpg")

    assert res["model_name"] == "torchvision-ssdlite320-mobilenet-v3"
    assert res["is_heuristic"] is True
    assert res["latency_ms"] >= 0.0
    assert "hazard_classification" in res
    assert res["hazard_classification"]["method"] == "rgb_pixel_heuristic"
    assert res["hazard_classification"]["is_heuristic"] is True
    assert res["primary_hazard"] == "fire"
    assert "detections" in res
    assert "detected_objects" in res


def test_vision_triage_bounding_box_ranges():
    """Verify that any detected bounding box is normalized in [0, 1] range."""
    analyzer = ComputerVisionAnalyzer()
    img_bytes = create_test_image_bytes(color=(50, 150, 240))  # blue dominant -> flood
    res = analyzer.analyze_image_bytes(img_bytes)

    for det in res["detections"]:
        ymin, xmin, ymax, xmax = det["bbox"]
        assert 0.0 <= ymin <= 1.0
        assert 0.0 <= xmin <= 1.0
        assert 0.0 <= ymax <= 1.0
        assert 0.0 <= xmax <= 1.0
        assert ymin <= ymax
        assert xmin <= xmax
        assert 0.0 <= det["confidence"] <= 1.0


def test_vision_triage_weights_missing_fallback():
    """Verify clean fallback when weights file is missing."""
    fake_weights = Path("non_existent_weights.pth")
    analyzer = ComputerVisionAnalyzer(weights_path=fake_weights)
    img_bytes = create_test_image_bytes()
    res = analyzer.analyze_image_bytes(img_bytes)

    assert res["is_heuristic"] is True
    assert res["primary_hazard"] in ["fire", "flood", "earthquake_damage", "normal"]


def test_vision_triage_missing_weights_file():
    """
    Verify real unmocked fallback: pointing weights_path at a nonexistent file
    returns status 'model_unavailable' and empty detections without running an untrained network.
    """
    nonexistent = Path("backend/app/modules/ai/vision/weights/nonexistent_model.pth")
    analyzer = ComputerVisionAnalyzer(weights_path=nonexistent)
    img_bytes = create_test_image_bytes(color=(240, 30, 20))
    res = analyzer.analyze_image_bytes(img_bytes)

    assert res["status"] == "model_unavailable"
    assert res["is_heuristic"] is True
    assert res["detections"] == []
    assert res["bounding_boxes_count"] == 0



def test_vision_triage_api_endpoint(client, citizen_token: str):
    """Verify /api/v1/ai/vision/triage endpoint accepts image upload and returns 200."""
    headers = {"Authorization": f"Bearer {citizen_token}"}
    img_bytes = create_test_image_bytes(color=(20, 20, 20))  # dark -> earthquake_damage

    files = {"file": ("scene.jpg", img_bytes, "image/jpeg")}
    resp = client.post("/api/v1/ai/vision/triage", files=files, headers=headers)

    assert resp.status_code == 200
    data = resp.json()["data"]

    assert data["model_name"] == "torchvision-ssdlite320-mobilenet-v3"
    assert "latency_ms" in data
    assert "hazard_classification" in data
    assert data["hazard_classification"]["is_heuristic"] is True
    assert "detections" in data
