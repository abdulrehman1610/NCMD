"""Dataset ingestion, storage persistence, versioning, splitting, and item streaming."""

from __future__ import annotations

import csv
import io
import json
import mimetypes
import wave
import zipfile
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlmodel import Session, select

from app.core.database import serialize_model
from app.models.dataset import Dataset, DatasetItem
from app.schemas.dataset import DatasetCreate
from app.services.dataset_types import normalize_dataset_format
from app.services.project_service import get_project_or_404
from app.services.storage_service import build_dataset_item_key, sha256_bytes, storage


def get_dataset_or_404(session: Session, dataset_id: int) -> Dataset:
    dataset = session.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset


def _extract_image_dimensions(raw: bytes) -> tuple[Optional[int], Optional[int]]:
    try:
        with Image.open(io.BytesIO(raw)) as img:
            return int(img.width), int(img.height)
    except (UnidentifiedImageError, OSError, ValueError):
        return None, None


def _extract_modality_metadata(dataset_format: str, filename: str, raw: bytes) -> dict[str, object]:
    fmt = normalize_dataset_format(dataset_format)
    if fmt == "csv":
        try:
            text = raw.decode("utf-8-sig")
            delimiter = "\t" if filename.lower().endswith(".tsv") else ","
            rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
            headers = rows[0] if rows else []
            return {
                "rows": max(0, len(rows) - 1),
                "columns": len(headers),
                "headers": headers[:20],
            }
        except Exception:
            return {"parse_error": True}
    if fmt == "text":
        try:
            text = raw.decode("utf-8")
            lines = [ln for ln in text.splitlines() if ln.strip()]
            words = text.split()
            return {"lines": len(lines), "words": len(words), "chars": len(text)}
        except UnicodeDecodeError:
            return {"parse_error": True}
    if fmt == "audio":
        if filename.lower().endswith(".wav") or raw[:4] == b"RIFF":
            try:
                with wave.open(io.BytesIO(raw), "rb") as wf:
                    frames = wf.getnframes()
                    rate = wf.getframerate() or 1
                    return {
                        "channels": wf.getnchannels(),
                        "sample_rate": rate,
                        "duration_s": round(frames / rate, 3),
                    }
            except Exception:
                return {"parse_error": True}
        return {"extension": Path(filename).suffix.lower(), "size_bytes": len(raw)}
    if fmt == "video":
        return {"extension": Path(filename).suffix.lower(), "size_bytes": len(raw)}
    return {}


def _assign_split(index: int, total: int, train_ratio: float = 0.7, val_ratio: float = 0.2) -> str:
    if total <= 1:
        return "train"
    pos = index / max(total, 1)
    if pos < train_ratio:
        return "train"
    if pos < train_ratio + val_ratio:
        return "val"
    return "test"


def list_project_datasets(
    session: Session,
    project_id: int,
    limit: int = 50,
    offset: int = 0,
) -> list[Dataset]:
    get_project_or_404(session, project_id)
    stmt = select(Dataset).where(Dataset.project_id == project_id).offset(offset).limit(limit)
    return list(session.exec(stmt).all())


def create_dataset(session: Session, project_id: int, payload: DatasetCreate) -> Dataset:
    project = get_project_or_404(session, project_id)
    dataset = Dataset(
        project_id=project_id,
        name=payload.name,
        source=payload.source,
        format=payload.format,
        items=0,
    )
    session.add(dataset)
    project.datasets += 1
    session.add(project)
    session.commit()
    session.refresh(dataset)
    dataset.storage_uri = f"local://projects/{project_id}/datasets/{dataset.id}"
    session.add(dataset)
    session.commit()
    session.refresh(dataset)
    return dataset


def _store_item_bytes(
    session: Session,
    dataset: Dataset,
    filename: str,
    raw: bytes,
    content_type: str | None = None,
    split: str = "train",
    label_hint: str | None = None,
) -> DatasetItem:
    key = build_dataset_item_key(dataset.project_id, dataset.id, filename)
    uri = storage.save_bytes(key, raw)
    fmt = normalize_dataset_format(dataset.format)
    width, height = _extract_image_dimensions(raw) if fmt == "image" else (None, None)
    meta = _extract_modality_metadata(fmt, filename, raw)
    guessed_type = content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    item = DatasetItem(
        dataset_id=dataset.id,
        filename=Path(filename).name or "unnamed",
        storage_uri=uri,
        content_type=guessed_type,
        size_bytes=len(raw),
        sha256=sha256_bytes(raw),
        width=width,
        height=height,
        metadata_json=json.dumps(meta),
        label_hint=label_hint,
        split=split,
    )
    session.add(item)
    return item


def persist_files_to_dataset(
    session: Session,
    dataset: Dataset,
    files: list[UploadFile],
    auto_split: bool = True,
) -> list[DatasetItem]:
    saved_items: list[DatasetItem] = []
    raw_entries: list[tuple[str, bytes, str | None, str | None]] = []

    for upload in files:
        filename = upload.filename or "unnamed"
        raw = upload.file.read()
        if filename.lower().endswith(".zip") and zipfile.is_zipfile(io.BytesIO(raw)):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                for member in archive.infolist():
                    if member.is_dir() or member.filename.startswith("__MACOSX"):
                        continue
                    member_bytes = archive.read(member)
                    parts = [p for p in Path(member.filename).parts if p not in ("", ".")]
                    label_hint = parts[-2] if len(parts) >= 2 else None
                    raw_entries.append((Path(member.filename).name, member_bytes, None, label_hint))
        else:
            raw_entries.append((filename, raw, upload.content_type, None))

    total = len(raw_entries)
    for idx, (fname, data, ctype, label_hint) in enumerate(raw_entries):
        split = _assign_split(idx, total) if auto_split else "train"
        saved_items.append(
            _store_item_bytes(
                session,
                dataset,
                filename=fname,
                raw=data,
                content_type=ctype,
                split=split,
                label_hint=label_hint,
            )
        )

    dataset.items = len(
        session.exec(select(DatasetItem).where(DatasetItem.dataset_id == dataset.id)).all()
    ) + len(saved_items)
    session.add(dataset)
    session.commit()
    for item in saved_items:
        session.refresh(item)
    # Recompute exact count after commit
    dataset.items = len(
        session.exec(select(DatasetItem).where(DatasetItem.dataset_id == dataset.id)).all()
    )
    session.add(dataset)
    session.commit()
    session.refresh(dataset)
    return saved_items


def ingest_uploaded_dataset(
    session: Session,
    project_id: int,
    files: list[UploadFile],
    dataset_name: str = "uploaded-dataset",
    dataset_format: str = "image",
) -> dict[str, object]:
    project = get_project_or_404(session, project_id)
    normalized_fmt = normalize_dataset_format(dataset_format)
    dataset = Dataset(
        project_id=project_id,
        name=dataset_name,
        source="file upload",
        format=normalized_fmt,
        items=0,
        validation_status="pending",
    )
    session.add(dataset)
    project.datasets += 1
    session.add(project)
    session.commit()
    session.refresh(dataset)

    dataset.storage_uri = f"local://projects/{project_id}/datasets/{dataset.id}"
    session.add(dataset)
    session.commit()

    saved_items = persist_files_to_dataset(session, dataset, files)
    return {
        "status": "uploaded",
        "uploaded_count": len(saved_items),
        "files": [item.filename for item in saved_items],
        "dataset": serialize_model(dataset),
    }


def upload_to_existing_dataset(
    session: Session,
    dataset_id: int,
    files: list[UploadFile],
) -> dict[str, object]:
    dataset = get_dataset_or_404(session, dataset_id)
    saved_items = persist_files_to_dataset(session, dataset, files)
    return {
        "status": "uploaded",
        "uploaded_count": len(saved_items),
        "files": [item.filename for item in saved_items],
        "dataset": serialize_model(dataset),
    }


def list_dataset_items(
    session: Session,
    dataset_id: int,
    split: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DatasetItem]:
    get_dataset_or_404(session, dataset_id)
    stmt = select(DatasetItem).where(DatasetItem.dataset_id == dataset_id)
    if split:
        stmt = stmt.where(DatasetItem.split == split)
    items = list(session.exec(stmt).all())
    if search:
        needle = search.lower()
        items = [
            it
            for it in items
            if needle in it.filename.lower() or (it.label_hint and needle in it.label_hint.lower())
        ]
    return items[offset : offset + limit]


def get_dataset_item_or_404(session: Session, dataset_id: int, item_id: int) -> DatasetItem:
    get_dataset_or_404(session, dataset_id)
    item = session.get(DatasetItem, item_id)
    if not item or item.dataset_id != dataset_id:
        raise HTTPException(status_code=404, detail="Dataset item not found")
    return item


def create_dataset_version_snapshot(
    session: Session,
    dataset_id: int,
    name: str | None = None,
) -> Dataset:
    source_ds = get_dataset_or_404(session, dataset_id)
    project = get_project_or_404(session, source_ds.project_id)
    existing_versions = session.exec(
        select(Dataset).where(
            Dataset.project_id == source_ds.project_id,
            Dataset.name == (name or source_ds.name),
        )
    ).all()
    next_version = max((d.version for d in existing_versions), default=source_ds.version) + 1

    cloned = Dataset(
        project_id=source_ds.project_id,
        name=name or source_ds.name,
        source=f"snapshot:v{source_ds.version}",
        format=source_ds.format,
        version=next_version,
        validation_status=source_ds.validation_status,
        parent_version_id=source_ds.id,
        items=0,
    )
    session.add(cloned)
    project.datasets += 1
    session.add(project)
    session.commit()
    session.refresh(cloned)
    cloned.storage_uri = f"local://projects/{cloned.project_id}/datasets/{cloned.id}"

    source_items = session.exec(
        select(DatasetItem).where(DatasetItem.dataset_id == source_ds.id)
    ).all()
    for src_item in source_items:
        new_uri = src_item.storage_uri
        if src_item.storage_uri:
            try:
                raw = storage.read_bytes(src_item.storage_uri)
                new_key = build_dataset_item_key(cloned.project_id, cloned.id, src_item.filename)
                new_uri = storage.save_bytes(new_key, raw)
            except OSError:
                pass
        session.add(
            DatasetItem(
                dataset_id=cloned.id,
                filename=src_item.filename,
                storage_uri=new_uri,
                content_type=src_item.content_type,
                size_bytes=src_item.size_bytes,
                sha256=src_item.sha256,
                width=src_item.width,
                height=src_item.height,
                label_hint=src_item.label_hint,
                split=src_item.split,
            )
        )
    cloned.items = len(source_items)
    session.add(cloned)
    session.commit()
    session.refresh(cloned)
    return cloned


def rebalance_dataset_splits(
    session: Session,
    dataset_id: int,
    train_ratio: float = 0.7,
    val_ratio: float = 0.2,
) -> dict[str, int]:
    get_dataset_or_404(session, dataset_id)
    items = list(session.exec(select(DatasetItem).where(DatasetItem.dataset_id == dataset_id)).all())
    counts = {"train": 0, "val": 0, "test": 0}
    total = len(items)
    for idx, item in enumerate(items):
        split = _assign_split(idx, total, train_ratio=train_ratio, val_ratio=val_ratio)
        item.split = split
        counts[split] += 1
        session.add(item)
    session.commit()
    return counts
