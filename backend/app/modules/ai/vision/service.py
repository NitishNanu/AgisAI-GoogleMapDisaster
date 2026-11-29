"""
AegisAI / RescueNet AI — Computer Vision Intelligence Pipeline.

Provides:
- Pretrained Torchvision SSDLite320-MobileNetV3 object detection (people, vehicles, boats).
- Real bounding boxes and CPU inference latency measurement.
- Baseline RGB pixel-statistics hazard classification with explicit is_heuristic: true.
- Additive schema maintaining full backwards-compatibility.
"""

import io
import time
from pathlib import Path
from typing import Any
import structlog

logger = structlog.get_logger("aegis_ai.vision")

COCO_INSTANCE_CATEGORY_NAMES = [
    "__background__", "person", "bicycle", "car", "motorcycle", "airplane", "bus",
    "train", "truck", "boat", "traffic light", "fire hydrant", "N/A", "stop sign",
    "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
    "elephant", "bear", "zebra", "giraffe", "N/A", "backpack", "umbrella", "N/A", "N/A",
    "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball",
    "kite", "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
    "bottle", "N/A", "wine glass", "cup", "fork", "knife", "spoon", "bowl",
    "banana", "apple", "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza",
    "donut", "cake", "chair", "couch", "potted plant", "bed", "N/A", "dining table",
    "N/A", "N/A", "toilet", "N/A", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone",
    "microwave", "oven", "toaster", "sink", "refrigerator", "N/A", "book",
    "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush",
]

TARGET_DETECTION_CLASSES = {
    "person", "bicycle", "car", "motorcycle", "bus", "truck", "boat",
}


class ComputerVisionAnalyzer:
    """
    Unified Computer Vision analysis pipeline for emergency triage.
    Combines real Torchvision object detection with RGB pixel heuristic hazard classification.
    """

    def __init__(self, weights_path: Path | None = None):
        self._model: Any = None
        self._torch: Any = None
        self._is_loaded: bool = False

        base_dir = Path(__file__).resolve().parent
        self.weights_path = weights_path or (base_dir / "weights" / "ssdlite320_mobilenet_v3_large_coco.pth")

    def _lazy_load_model(self) -> None:
        """Loads torchvision SSDLite320 model safely from local weights."""
        if self._is_loaded:
            return

        if not self.weights_path.exists():
            logger.warning("vision_triage_weights_not_found_locally", path=str(self.weights_path))
            self._model = None
            self._is_loaded = True
            return

        try:
            import torch
            from torchvision.models.detection import ssdlite320_mobilenet_v3_large

            self._torch = torch
            model = ssdlite320_mobilenet_v3_large(weights=None, weights_backbone=None)
            state_dict = torch.load(self.weights_path, map_location="cpu", weights_only=True)
            model.load_state_dict(state_dict)
            logger.info("vision_triage_weights_loaded_from_local", path=str(self.weights_path))

            model.eval()
            self._model = model
            self._is_loaded = True
        except Exception as exc:
            logger.warning("vision_triage_model_load_failed", error=str(exc))
            self._model = None
            self._is_loaded = True

    def analyze_image_bytes(self, image_data: bytes, filename: str = "") -> dict[str, Any]:
        """
        Runs object detection and heuristic hazard classification on image bytes.
        Returns real bounding boxes, measured latency, and pixel-based hazard heuristics.
        """
        size_kb = len(image_data) / 1024.0

        from PIL import Image, ImageStat

        try:
            with Image.open(io.BytesIO(image_data)) as raw_img:
                rgb_img = raw_img.convert("RGB")
                width, height = rgb_img.size
                stat = ImageStat.Stat(rgb_img)
                r_mean, g_mean, b_mean = stat.mean[:3]
        except Exception:
            return {
                "model_name": "torchvision-ssdlite320-mobilenet-v3",
                "model_version": "v1.0.0",
                "model_type": "object_detection + heuristic_hazard",
                "is_heuristic": True,
                "status": "model_unavailable",
                "primary_hazard": "unknown",
                "confidence": 0.0,
                "detections": [],
                "detected_objects": [],
                "bounding_boxes_count": 0,
                "damage_severity_score": 0.0,
                "image_size_kb": round(size_kb, 2),
                "latency_ms": 0.0,
                "recommendation": "Unable to decode image bytes for visual analysis.",
                "note": "Corrupted or non-image byte stream provided.",
            }

        # 1. RGB Pixel Heuristic Hazard Classification
        if r_mean > g_mean * 1.20 and r_mean > b_mean * 1.20:
            primary_class = "fire"
            confidence = 0.91
        elif b_mean > r_mean * 1.15 and b_mean > g_mean * 1.05:
            primary_class = "flood"
            confidence = 0.89
        elif (r_mean + g_mean + b_mean) / 3.0 < 50.0:
            primary_class = "earthquake_damage"
            confidence = 0.82
        else:
            primary_class = "normal"
            confidence = 0.85

        hazard_classification = {
            "label": primary_class,
            "confidence": confidence,
            "method": "rgb_pixel_heuristic",
            "is_heuristic": True,
        }

        # 2. Torchvision Object Detection & Latency Measurement
        self._lazy_load_model()
        detections: list[dict[str, Any]] = []
        latency_ms = 0.0

        if self._model is not None and self._torch is not None:
            try:
                import torchvision.transforms.functional as TF

                tensor_img = TF.to_tensor(rgb_img)
                t_start = time.perf_counter()

                with self._torch.no_grad():
                    outputs = self._model([tensor_img])[0]

                latency_ms = (time.perf_counter() - t_start) * 1000.0

                boxes = outputs["boxes"].cpu().numpy()
                labels = outputs["labels"].cpu().numpy()
                scores = outputs["scores"].cpu().numpy()

                for box, label_idx, score in zip(boxes, labels, scores):
                    if score < 0.25:
                        continue
                    if label_idx < len(COCO_INSTANCE_CATEGORY_NAMES):
                        cls_name = COCO_INSTANCE_CATEGORY_NAMES[label_idx]
                    else:
                        cls_name = f"class_{label_idx}"

                    # Keep disaster-relevant objects or any high-confidence detection
                    if cls_name in TARGET_DETECTION_CLASSES or score >= 0.50:
                        xmin, ymin, xmax, ymax = box
                        # Normalized bbox [ymin, xmin, ymax, xmax] in [0, 1]
                        norm_box = [
                            max(0.0, min(1.0, round(float(ymin) / height, 4))),
                            max(0.0, min(1.0, round(float(xmin) / width, 4))),
                            max(0.0, min(1.0, round(float(ymax) / height, 4))),
                            max(0.0, min(1.0, round(float(xmax) / width, 4))),
                        ]
                        pixel_box = [
                            round(float(xmin), 1),
                            round(float(ymin), 1),
                            round(float(xmax), 1),
                            round(float(ymax), 1),
                        ]
                        detections.append({
                            "class": cls_name,
                            "confidence": round(float(score), 4),
                            "bbox": norm_box,
                            "bbox_pixels": pixel_box,
                        })
            except Exception as exc:
                logger.warning("torchvision_inference_failed", error=str(exc))

        # Backward compatible detected_objects structure
        detected_objects = [
            {
                "class": d["class"],
                "confidence": d["confidence"],
                "bbox": d["bbox_pixels"],
            }
            for d in detections
        ]

        has_critical = any(d["class"] in ["person", "car", "bus", "truck", "boat"] for d in detections)
        if primary_class != "normal":
            rec = "High priority dispatch required: Persons/assets detected near hazard zone." if has_critical else f"Active {primary_class} hazard detected."
            damage_score = 0.82
        else:
            rec = "No immediate structural hazard detected."
            damage_score = 0.10

        return {
            "model_name": "torchvision-ssdlite320-mobilenet-v3",
            "model_version": "v1.0.0",
            "model_type": "torchvision_object_detection + heuristic_hazard",
            "status": "success" if self._model is not None else "model_unavailable",
            "is_heuristic": True,
            "primary_hazard": primary_class,
            "confidence": confidence,
            "hazard_classification": hazard_classification,
            "detections": detections,
            "detected_objects": detected_objects,
            "bounding_boxes_count": len(detections),
            "damage_severity_score": damage_score,
            "image_size_kb": round(size_kb, 2),
            "latency_ms": round(latency_ms, 2),
            "recommendation": rec,
            "note": "Pretrained torchvision SSDLite320-MobileNetV3 for object detection; hazard classification is RGB pixel-statistics heuristic baseline.",
        }


cv_analyzer = ComputerVisionAnalyzer()
