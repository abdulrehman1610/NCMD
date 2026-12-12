"""AI pipeline validation and training specification primitives aligned with docs/AI_PIPELINE.md."""

from __future__ import annotations

import csv
import io
import json
import wave
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from PIL import Image, UnidentifiedImageError

from app.models.dataset import Annotation, DatasetItem
from app.services.dataset_types import normalize_dataset_format
from app.services.storage_service import storage


@dataclass
class ValidationReport:
    dataset_id: int
    total_items: int
    status: str = "passed"
    health_score: int = 100
    corrupt_item_ids: list[int] = field(default_factory=list)
    duplicate_item_ids: list[int] = field(default_factory=list)
    unlabeled_item_ids: list[int] = field(default_factory=list)
    dimension_warning_ids: list[int] = field(default_factory=list)
    class_distribution: dict[str, int] = field(default_factory=dict)
    issues: list[dict[str, Any]] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    passed: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "status": self.status,
            "passed": self.passed,
            "health_score": self.health_score,
            "total_items": self.total_items,
            "corrupt_count": len(self.corrupt_item_ids),
            "duplicate_count": len(self.duplicate_item_ids),
            "unlabeled_count": len(self.unlabeled_item_ids),
            "corrupt_item_ids": self.corrupt_item_ids,
            "duplicate_item_ids": self.duplicate_item_ids,
            "unlabeled_item_ids": self.unlabeled_item_ids,
            "dimension_warning_ids": self.dimension_warning_ids,
            "class_distribution": self.class_distribution,
            "issues": self.issues,
            "suggestions": self.suggestions,
        }


@dataclass
class TrainingJobSpec:
    project_id: int
    dataset_id: int | None
    framework: str
    model: str
    epochs: int = 50
    batch_size: int = 16
    learning_rate: float = 0.001
    mixed_precision: bool = True


def _is_valid_image_bytes(raw: bytes) -> tuple[bool, int | None, int | None]:
    try:
        with Image.open(io.BytesIO(raw)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw)) as img2:
            return True, int(img2.width), int(img2.height)
    except (UnidentifiedImageError, OSError, ValueError):
        return False, None, None


def _validate_modality_file(
    dataset_format: str,
    filename: str,
    raw: bytes,
) -> tuple[bool, bool, str | None]:
    """Return (is_valid, has_dimension_or_schema_warning, warning_detail)."""
    fmt = normalize_dataset_format(dataset_format)
    if not raw:
        return False, False, "Empty file"

    if fmt == "image":
        ok, width, height = _is_valid_image_bytes(raw)
        if not ok:
            return False, False, "Corrupt image"
        if width and height and (
            min(width, height) < 16 or max(width, height) / max(min(width, height), 1) > 8
        ):
            return True, True, "Extreme aspect ratio or tiny image"
        return True, False, None

    if fmt == "csv":
        try:
            text = raw.decode("utf-8-sig")
            delimiter = "\t" if filename.lower().endswith(".tsv") else ","
            rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
        except Exception:
            return False, False, "Invalid CSV encoding"
        if len(rows) < 2 or not rows[0]:
            return False, False, "CSV missing header or data rows"
        expected_cols = len(rows[0])
        inconsistent = any(len(r) != expected_cols for r in rows[1:] if any(cell.strip() for cell in r))
        has_missing = any(any(cell.strip() == "" for cell in r) for r in rows[1:])
        return True, (inconsistent or has_missing), (
            "Inconsistent columns or missing cells in CSV" if (inconsistent or has_missing) else None
        )

    if fmt == "text":
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return False, False, "Invalid UTF-8 text"
        if not text.strip():
            return False, False, "Empty text document"
        lower = filename.lower()
        if lower.endswith(".json"):
            try:
                json.loads(text)
            except json.JSONDecodeError:
                return False, False, "Malformed JSON file"
        elif lower.endswith(".jsonl"):
            try:
                for line in text.splitlines():
                    if line.strip():
                        json.loads(line)
            except json.JSONDecodeError:
                return False, False, "Malformed JSONL line"
        return True, False, None

    if fmt == "audio":
        if filename.lower().endswith(".wav") or raw[:4] == b"RIFF":
            try:
                with wave.open(io.BytesIO(raw), "rb") as wf:
                    if wf.getnframes() <= 0 or wf.getframerate() <= 0:
                        return False, False, "Empty WAV stream"
                return True, False, None
            except Exception:
                return False, False, "Corrupt WAV audio"
        # Check common compressed audio headers (MP3 ID3/sync, FLAC, OGG, M4A)
        valid_magic = (
            raw.startswith(b"ID3")
            or raw[:2] in {b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"}
            or raw.startswith(b"fLaC")
            or raw.startswith(b"OggS")
            or b"ftyp" in raw[:16]
        )
        return valid_magic, False, None if valid_magic else "Unrecognized audio header"

    if fmt == "video":
        valid_magic = (
            b"ftyp" in raw[:16]
            or raw.startswith(b"\x1a\x45\xdf\xa3")  # MKV / WebM
            or raw.startswith(b"RIFF")  # AVI
        )
        return valid_magic, False, None if valid_magic else "Unrecognized video container header"

    return True, False, None


def run_dataset_integrity_checks(
    dataset_id: int,
    items: list[DatasetItem],
    annotations: list[Annotation],
    dataset_format: str = "image",
) -> ValidationReport:
    fmt = normalize_dataset_format(dataset_format)
    report = ValidationReport(dataset_id=dataset_id, total_items=len(items))
    if not items:
        report.status = "warning"
        report.passed = False
        report.health_score = 40
        report.issues.append({"type": "empty_dataset", "severity": "warning", "message": "Dataset has no items yet."})
        report.suggestions.append(f"Upload {fmt} files or import a ZIP archive to populate this dataset.")
        return report

    ann_by_item: dict[int, list[Annotation]] = {}
    for ann in annotations:
        if ann.item_id is not None:
            ann_by_item.setdefault(ann.item_id, []).append(ann)

    seen_hashes: dict[str, int] = {}
    class_counts: Counter[str] = Counter()

    for item in items:
        item_id = int(item.id or 0)
        # 1. Modality-specific file integrity check
        if item.storage_uri:
            try:
                raw = storage.read_bytes(item.storage_uri)
                ok, has_warn, _ = _validate_modality_file(fmt, item.filename, raw)
                if not ok:
                    report.corrupt_item_ids.append(item_id)
                elif has_warn:
                    report.dimension_warning_ids.append(item_id)
            except OSError:
                report.corrupt_item_ids.append(item_id)

        # 2. Duplicate detection via SHA-256
        if item.sha256:
            if item.sha256 in seen_hashes:
                report.duplicate_item_ids.append(item_id)
            else:
                seen_hashes[item.sha256] = item_id

        # 3. Label presence & class balance (CSV datasets carry target columns internally)
        item_anns = ann_by_item.get(item_id, [])
        if item_anns:
            for ann in item_anns:
                class_counts[ann.label] += 1
        elif item.label_hint:
            class_counts[item.label_hint] += 1
        elif fmt != "csv":
            report.unlabeled_item_ids.append(item_id)

    report.class_distribution = dict(class_counts)
    penalty = 0

    if report.corrupt_item_ids:
        penalty += min(45, len(report.corrupt_item_ids) * 15)
        report.issues.append(
            {
                "type": f"corrupt_{fmt}_files",
                "severity": "error",
                "count": len(report.corrupt_item_ids),
                "message": f"{len(report.corrupt_item_ids)} corrupt or invalid {fmt} file(s) found.",
            }
        )
        report.suggestions.append("Run remediation with remove_corrupt=true to quarantine unreadable files.")

    if report.duplicate_item_ids:
        penalty += min(25, len(report.duplicate_item_ids) * 8)
        report.issues.append(
            {
                "type": "duplicate_files",
                "severity": "warning",
                "count": len(report.duplicate_item_ids),
                "message": f"{len(report.duplicate_item_ids)} exact duplicate file(s) detected by SHA-256.",
            }
        )
        report.suggestions.append("Run remediation with remove_duplicates=true to avoid data leakage across splits.")

    if report.unlabeled_item_ids:
        penalty += min(20, int(20 * len(report.unlabeled_item_ids) / len(items)))
        report.issues.append(
            {
                "type": "missing_labels",
                "severity": "warning",
                "count": len(report.unlabeled_item_ids),
                "message": f"{len(report.unlabeled_item_ids)} {fmt} item(s) have no label or annotation yet.",
            }
        )
        report.suggestions.append("Annotate missing items or run Auto-Label before starting training.")

    if report.dimension_warning_ids:
        penalty += 5
        warn_type = "csv_schema_warning" if fmt == "csv" else "dimension_anomaly"
        warn_msg = (
            f"{len(report.dimension_warning_ids)} CSV file(s) have missing cells or uneven columns."
            if fmt == "csv"
            else f"{len(report.dimension_warning_ids)} image(s) have extreme aspect ratios or tiny dimensions."
        )
        report.issues.append(
            {
                "type": warn_type,
                "severity": "warning",
                "count": len(report.dimension_warning_ids),
                "message": warn_msg,
            }
        )
        report.suggestions.append(
            "Run 'Clean & Deduplicate CSV' preprocessing before training."
            if fmt == "csv"
            else "Apply resize preprocessing in the Augmentation pipeline."
        )

    if len(class_counts) >= 2:
        max_c = max(class_counts.values())
        min_c = min(class_counts.values())
        if max_c >= 3 * max(min_c, 1):
            penalty += 10
            report.issues.append(
                {
                    "type": "class_imbalance",
                    "severity": "warning",
                    "message": f"Class imbalance detected (max={max_c}, min={min_c}).",
                }
            )
            report.suggestions.append("Use augmentation on minority classes or collect more balanced samples.")

    report.health_score = max(0, 100 - penalty)
    if report.corrupt_item_ids:
        report.status = "failed"
        report.passed = False
    elif report.issues:
        report.status = "warning"
        report.passed = True
    else:
        report.status = "passed"
        report.passed = True
    return report


def validate_dataset_stub(dataset_id: int, item_count: int) -> ValidationReport:
    """Backward-compatible helper returning a minimal report when no items are loaded."""
    issues = [] if item_count > 0 else [{"type": "empty_dataset", "severity": "warning", "message": "Dataset has no items yet."}]
    return ValidationReport(dataset_id=dataset_id, total_items=item_count, issues=issues, passed=not issues)
