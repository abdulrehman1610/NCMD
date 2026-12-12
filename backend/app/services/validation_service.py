"""Dataset validation and guided remediation service."""

from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session, select

from app.models.dataset import Annotation, DatasetItem, DatasetValidationRecord
from app.services.dataset_service import get_dataset_or_404, rebalance_dataset_splits
from app.services.storage_service import storage
from app.workers.pipeline import run_dataset_integrity_checks


def run_dataset_validation(session: Session, dataset_id: int) -> dict[str, Any]:
    dataset = get_dataset_or_404(session, dataset_id)
    items = list(session.exec(select(DatasetItem).where(DatasetItem.dataset_id == dataset_id)).all())
    annotations = list(session.exec(select(Annotation).where(Annotation.dataset_id == dataset_id)).all())

    report = run_dataset_integrity_checks(
        dataset_id,
        items,
        annotations,
        dataset_format=dataset.format,
    )
    payload = report.to_dict()
    payload["dataset_format"] = dataset.format

    record = DatasetValidationRecord(
        dataset_id=dataset_id,
        status=report.status,
        health_score=report.health_score,
        total_items=report.total_items,
        corrupt_count=len(report.corrupt_item_ids),
        duplicate_count=len(report.duplicate_item_ids),
        unlabeled_count=len(report.unlabeled_item_ids),
        report_json=json.dumps(payload),
    )
    session.add(record)

    dataset.validation_status = report.status
    dataset.items = len(items)
    session.add(dataset)
    session.commit()
    session.refresh(record)

    payload["validation_id"] = record.id
    payload["created_at"] = record.created_at.isoformat()
    return payload


def get_latest_validation(session: Session, dataset_id: int) -> dict[str, Any]:
    get_dataset_or_404(session, dataset_id)
    records = list(
        session.exec(
            select(DatasetValidationRecord).where(DatasetValidationRecord.dataset_id == dataset_id)
        ).all()
    )
    if not records:
        return run_dataset_validation(session, dataset_id)
    latest = records[-1]
    data = json.loads(latest.report_json)
    data["validation_id"] = latest.id
    data["created_at"] = latest.created_at.isoformat()
    return data


def remediate_dataset(
    session: Session,
    dataset_id: int,
    remove_corrupt: bool = True,
    remove_duplicates: bool = True,
    rebalance: bool = False,
) -> dict[str, Any]:
    dataset = get_dataset_or_404(session, dataset_id)
    report = run_dataset_validation(session, dataset_id)

    ids_to_remove: set[int] = set()
    if remove_corrupt:
        ids_to_remove.update(report.get("corrupt_item_ids", []))
    if remove_duplicates:
        ids_to_remove.update(report.get("duplicate_item_ids", []))

    removed_count = 0
    for item_id in ids_to_remove:
        item = session.get(DatasetItem, item_id)
        if item and item.dataset_id == dataset_id:
            if item.storage_uri:
                try:
                    storage.delete(item.storage_uri)
                except OSError:
                    pass
            session.delete(item)
            removed_count += 1

    session.commit()

    split_counts = None
    if rebalance:
        split_counts = rebalance_dataset_splits(session, dataset_id)

    remaining = list(session.exec(select(DatasetItem).where(DatasetItem.dataset_id == dataset_id)).all())
    dataset.items = len(remaining)
    session.add(dataset)
    session.commit()

    refreshed_report = run_dataset_validation(session, dataset_id)
    return {
        "dataset_id": dataset_id,
        "removed_items": removed_count,
        "rebalanced_splits": split_counts,
        "validation": refreshed_report,
    }
