"""
AegisAI - Download & Setup Script for Computer Vision SSDLite320 Weights.

Downloads the official pretrained Torchvision SSDLite320-MobileNetV3 COCO checkpoint
and places it into backend/app/modules/ai/vision/weights/ssdlite320_mobilenet_v3_large_coco.pth.
"""

import sys
import urllib.request
from pathlib import Path

WEIGHTS_URL = "https://download.pytorch.org/models/ssdlite320_mobilenet_v3_large_coco-a7954395.pth"
TARGET_DIR = Path(__file__).resolve().parent.parent / "backend" / "app" / "modules" / "ai" / "vision" / "weights"
TARGET_FILE = TARGET_DIR / "ssdlite320_mobilenet_v3_large_coco.pth"


def main():
    print("=" * 70)
    print("AegisAI Vision Model Weights Setup")
    print("=" * 70)

    TARGET_DIR.mkdir(parents=True, exist_ok=True)

    if TARGET_FILE.exists():
        size_mb = TARGET_FILE.stat().st_size / (1024 * 1024)
        print(f"Weights file already exists at: {TARGET_FILE}")
        print(f"File size: {size_mb:.2f} MB")
        return

    print(f"Downloading pretrained weights from PyTorch CDN:")
    print(f"URL: {WEIGHTS_URL}")
    print(f"Destination: {TARGET_FILE}")

    try:
        urllib.request.urlretrieve(WEIGHTS_URL, TARGET_FILE)
        size_mb = TARGET_FILE.stat().st_size / (1024 * 1024)
        print(f"Download complete! Saved {size_mb:.2f} MB to {TARGET_FILE}")
    except Exception as exc:
        print(f"Download failed: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
