"""Single source of truth for supported dataset modalities and their tailored options."""

from __future__ import annotations

from typing import Any, Literal

DatasetFormat = Literal["image", "video", "csv", "audio", "text"]

DATASET_TYPE_PROFILES: dict[str, dict[str, Any]] = {
    "image": {
        "id": "image",
        "label": "Image (Computer Vision)",
        "accept": "image/*,.zip",
        "extensions": [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".zip"],
        "upload_hint": "Upload PNG/JPG/WebP images or a ZIP archive with class subfolders.",
        "annotation_modes": [
            {"value": "bbox", "label": "Bounding Box (B)"},
            {"value": "polygon", "label": "Polygon (P)"},
            {"value": "classification", "label": "Image Classification"},
            {"value": "keypoint", "label": "Keypoints"},
            {"value": "ocr", "label": "OCR Region"},
        ],
        "preprocessing_action": {
            "label": "Augment (Flip + Resize)",
            "operation": "image_augment",
            "defaults": {
                "resize_width": 224,
                "resize_height": 224,
                "horizontal_flip": True,
                "brightness": 1.1,
            },
        },
        "export_formats": [
            {"value": "coco", "label": "COCO JSON ZIP"},
            {"value": "yolo", "label": "YOLO Labels ZIP"},
            {"value": "voc", "label": "Pascal VOC XML ZIP"},
            {"value": "csv", "label": "Classification CSV ZIP"},
        ],
        "compatible_tasks": [
            {"value": "classification", "label": "Image Classification"},
            {"value": "detection", "label": "Object Detection"},
            {"value": "segmentation", "label": "Segmentation"},
            {"value": "multimodal", "label": "Multimodal / Zero-Shot"},
        ],
        "supports_canvas": True,
    },
    "video": {
        "id": "video",
        "label": "Video (Frame & Action Analytics)",
        "accept": "video/*,.mp4,.mov,.avi,.mkv,.webm,.zip",
        "extensions": [".mp4", ".mov", ".avi", ".mkv", ".webm", ".zip"],
        "upload_hint": "Upload MP4/MOV/AVI/WebM video clips or a ZIP archive.",
        "annotation_modes": [
            {"value": "classification", "label": "Action / Clip Label"},
            {"value": "bbox", "label": "Keyframe Bounding Box"},
            {"value": "keypoint", "label": "Pose / Track Keypoints"},
        ],
        "preprocessing_action": {
            "label": "Prepare Frame Index (1 FPS)",
            "operation": "video_prepare",
            "defaults": {"frame_rate": 1},
        },
        "export_formats": [
            {"value": "coco", "label": "Keyframe COCO ZIP"},
            {"value": "yolo", "label": "Keyframe YOLO ZIP"},
            {"value": "csv", "label": "Video Manifest CSV ZIP"},
        ],
        "compatible_tasks": [
            {"value": "detection", "label": "Video Object Detection"},
            {"value": "classification", "label": "Action Recognition"},
            {"value": "segmentation", "label": "Video Segmentation"},
        ],
        "supports_canvas": False,
    },
    "csv": {
        "id": "csv",
        "label": "CSV / Tabular Data",
        "accept": ".csv,.tsv,.zip",
        "extensions": [".csv", ".tsv", ".zip"],
        "upload_hint": "Upload structured CSV or TSV files with a header row.",
        "annotation_modes": [
            {"value": "classification", "label": "Target Label / Schema"},
        ],
        "preprocessing_action": {
            "label": "Clean & Deduplicate CSV",
            "operation": "csv_clean",
            "defaults": {"drop_empty_rows": True, "deduplicate_rows": True},
        },
        "export_formats": [
            {"value": "csv", "label": "Cleaned CSV ZIP"},
            {"value": "jsonl", "label": "Records JSONL ZIP"},
        ],
        "compatible_tasks": [
            {"value": "tabular", "label": "Tabular Classification / Regression"},
        ],
        "supports_canvas": False,
    },
    "audio": {
        "id": "audio",
        "label": "Audio / Speech",
        "accept": "audio/*,.wav,.mp3,.flac,.ogg,.m4a,.zip",
        "extensions": [".wav", ".mp3", ".flac", ".ogg", ".m4a", ".zip"],
        "upload_hint": "Upload WAV/MP3/FLAC/OGG clips or a ZIP archive organized by class.",
        "annotation_modes": [
            {"value": "classification", "label": "Audio Class / Sound Event"},
            {"value": "ocr", "label": "Speech Transcript"},
        ],
        "preprocessing_action": {
            "label": "Prepare Audio Manifest",
            "operation": "audio_prepare",
            "defaults": {"normalize_audio": True},
        },
        "export_formats": [
            {"value": "csv", "label": "Audio Manifest CSV ZIP"},
            {"value": "jsonl", "label": "Transcript JSONL ZIP"},
        ],
        "compatible_tasks": [
            {"value": "audio", "label": "Speech-to-Text & Audio Classification"},
        ],
        "supports_canvas": False,
    },
    "text": {
        "id": "text",
        "label": "Text / NLP Documents",
        "accept": ".txt,.json,.jsonl,.md,.zip",
        "extensions": [".txt", ".json", ".jsonl", ".md", ".zip"],
        "upload_hint": "Upload TXT, Markdown, JSON, or JSONL documents (or a ZIP archive).",
        "annotation_modes": [
            {"value": "classification", "label": "Document / Sentiment Class"},
            {"value": "ocr", "label": "Entity / Span Tag"},
        ],
        "preprocessing_action": {
            "label": "Normalize & Clean Text",
            "operation": "text_clean",
            "defaults": {"lowercase_text": True, "strip_extra_whitespace": True},
        },
        "export_formats": [
            {"value": "jsonl", "label": "NLP JSONL ZIP"},
            {"value": "csv", "label": "Text Classification CSV ZIP"},
        ],
        "compatible_tasks": [
            {"value": "nlp", "label": "Text Classification & Embeddings"},
        ],
        "supports_canvas": False,
    },
}


def normalize_dataset_format(fmt: str | None) -> DatasetFormat:
    cleaned = (fmt or "image").strip().lower()
    if cleaned in DATASET_TYPE_PROFILES:
        return cleaned  # type: ignore[return-value]
    return "image"


def get_dataset_type_profile(fmt: str | None) -> dict[str, Any]:
    return DATASET_TYPE_PROFILES[normalize_dataset_format(fmt)]


def list_dataset_type_profiles() -> list[dict[str, Any]]:
    return list(DATASET_TYPE_PROFILES.values())
