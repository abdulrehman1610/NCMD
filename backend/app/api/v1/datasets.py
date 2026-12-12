"""Dataset management, upload, streaming, versioning, and import endpoints."""

from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.api.deps import CurrentUser, PaginationDep, SessionDep
from app.models.dataset import Dataset, DatasetItem
from app.schemas.dataset import DatasetCreate
from app.services import augmentation_service, dataset_service, dataset_types, validation_service
from app.services.augmentation_service import AugmentationRequest, ExportFormat
from app.services.storage_service import storage

router = APIRouter(tags=["datasets"])


class SplitConfigPayload(BaseModel):
    train_ratio: float = 0.7
    val_ratio: float = 0.2


class SnapshotPayload(BaseModel):
    name: Optional[str] = None


class RemediatePayload(BaseModel):
    remove_corrupt: bool = True
    remove_duplicates: bool = True
    rebalance_splits: bool = False


@router.get("/datasets/types")
def list_supported_dataset_types() -> dict[str, object]:
    return {"types": dataset_types.list_dataset_type_profiles()}


@router.get("/datasets/{dataset_id}/options")
def get_dataset_options(
    dataset_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> dict[str, object]:
    dataset = dataset_service.get_dataset_or_404(session, dataset_id)
    profile = dataset_types.get_dataset_type_profile(dataset.format)
    return {"dataset_id": dataset.id, "format": dataset.format, **profile}


@router.get("/projects/{project_id}/datasets", response_model=list[Dataset])
def list_project_datasets(
    project_id: int,
    current_user: CurrentUser,
    session: SessionDep,
    pagination: PaginationDep,
) -> list[Dataset]:
    return dataset_service.list_project_datasets(
        session,
        project_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post("/projects/{project_id}/datasets", response_model=Dataset)
def create_dataset(
    project_id: int,
    payload: DatasetCreate,
    current_user: CurrentUser,
    session: SessionDep,
) -> Dataset:
    return dataset_service.create_dataset(session, project_id, payload)


@router.post("/projects/{project_id}/datasets/upload")
def upload_dataset(
    project_id: int,
    files: Annotated[list[UploadFile], File()],
    current_user: CurrentUser,
    session: SessionDep,
    dataset_format: str = Form("image"),
    dataset_name: str = Form("uploaded-dataset"),
) -> dict[str, object]:
    return dataset_service.ingest_uploaded_dataset(
        session,
        project_id,
        files,
        dataset_name=dataset_name,
        dataset_format=dataset_format,
    )


@router.post("/projects/{project_id}/datasets/import")
def import_dataset(
    project_id: int,
    files: Annotated[list[UploadFile], File()],
    current_user: CurrentUser,
    session: SessionDep,
    name: str = "imported-dataset",
    dataset_format: str = "image",
) -> dict[str, object]:
    return dataset_service.ingest_uploaded_dataset(
        session,
        project_id,
        files,
        dataset_name=name,
        dataset_format=dataset_format,
    )


@router.post("/datasets/{dataset_id}/upload")
def upload_to_dataset(
    dataset_id: int,
    files: Annotated[list[UploadFile], File()],
    current_user: CurrentUser,
    session: SessionDep,
) -> dict[str, object]:
    return dataset_service.upload_to_existing_dataset(session, dataset_id, files)


@router.get("/datasets/{dataset_id}/items", response_model=list[DatasetItem])
def list_dataset_items(
    dataset_id: int,
    current_user: CurrentUser,
    session: SessionDep,
    pagination: PaginationDep,
    split: Optional[str] = None,
    search: Optional[str] = None,
) -> list[DatasetItem]:
    return dataset_service.list_dataset_items(
        session,
        dataset_id,
        split=split,
        search=search,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get("/datasets/{dataset_id}/items/{item_id}/file")
def download_dataset_item_file(
    dataset_id: int,
    item_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> FileResponse:
    item = dataset_service.get_dataset_item_or_404(session, dataset_id, item_id)
    if not item.storage_uri:
        raise HTTPException(status_code=404, detail="Item has no stored file")
    path = storage.resolve_local_path(item.storage_uri)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found on disk")
    return FileResponse(path, media_type=item.content_type, filename=item.filename)


@router.post("/datasets/{dataset_id}/snapshot", response_model=Dataset)
def snapshot_dataset_version(
    dataset_id: int,
    current_user: CurrentUser,
    session: SessionDep,
    payload: Optional[SnapshotPayload] = None,
) -> Dataset:
    return dataset_service.create_dataset_version_snapshot(
        session,
        dataset_id,
        name=payload.name if payload else None,
    )


@router.post("/datasets/{dataset_id}/splits")
def update_dataset_splits(
    dataset_id: int,
    payload: SplitConfigPayload,
    current_user: CurrentUser,
    session: SessionDep,
) -> dict[str, int]:
    return dataset_service.rebalance_dataset_splits(
        session,
        dataset_id,
        train_ratio=payload.train_ratio,
        val_ratio=payload.val_ratio,
    )


@router.post("/datasets/{dataset_id}/validate")
def trigger_dataset_validation(
    dataset_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> dict[str, object]:
    return validation_service.run_dataset_validation(session, dataset_id)


@router.get("/datasets/{dataset_id}/validation")
def get_dataset_validation(
    dataset_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> dict[str, object]:
    return validation_service.get_latest_validation(session, dataset_id)


@router.post("/datasets/{dataset_id}/remediate")
def remediate_dataset(
    dataset_id: int,
    payload: RemediatePayload,
    current_user: CurrentUser,
    session: SessionDep,
) -> dict[str, object]:
    return validation_service.remediate_dataset(
        session,
        dataset_id,
        remove_corrupt=payload.remove_corrupt,
        remove_duplicates=payload.remove_duplicates,
        rebalance=payload.rebalance_splits,
    )


@router.post("/datasets/{dataset_id}/augment", response_model=Dataset)
def augment_dataset(
    dataset_id: int,
    payload: AugmentationRequest,
    current_user: CurrentUser,
    session: SessionDep,
) -> Dataset:
    return augmentation_service.apply_dataset_augmentation(session, dataset_id, payload)


@router.post("/datasets/{dataset_id}/export")
def export_dataset(
    dataset_id: int,
    current_user: CurrentUser,
    session: SessionDep,
    format: ExportFormat = "coco",
) -> Response:
    archive_bytes = augmentation_service.export_dataset_archive(
        session,
        dataset_id,
        export_format=format,
    )
    return Response(
        content=archive_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="dataset_{dataset_id}_{format}.zip"'
        },
    )
