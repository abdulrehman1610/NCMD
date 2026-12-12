"""Dataset, dataset item, and annotation models."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.project import Project


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Dataset(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    name: str
    source: str
    items: int = 0
    format: str = Field(default="image")
    version: int = Field(default=1)
    validation_status: str = Field(default="pending")
    storage_uri: str = Field(default="")
    parent_version_id: Optional[int] = Field(default=None)

    project: Optional["Project"] = Relationship(back_populates="datasets_rel")


class DatasetItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    dataset_id: int = Field(foreign_key="dataset.id", index=True)
    filename: str
    storage_uri: str = ""
    content_type: str = "application/octet-stream"
    size_bytes: int = Field(default=0)
    sha256: str = Field(default="", index=True)
    width: Optional[int] = Field(default=None)
    height: Optional[int] = Field(default=None)
    metadata_json: str = Field(default="{}")
    label_hint: Optional[str] = Field(default=None)
    split: str = Field(default="train")
    created_at: datetime = Field(default_factory=_utc_now)


class LabelSchema(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    dataset_id: int = Field(foreign_key="dataset.id", index=True)
    name: str
    color: str = Field(default="#4f8cff")
    task_type: str = Field(default="detection")
    created_at: datetime = Field(default_factory=_utc_now)


class Annotation(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    dataset_id: int = Field(foreign_key="dataset.id", index=True)
    item_id: Optional[int] = Field(default=None, foreign_key="datasetitem.id", index=True)
    label: str
    geometry_type: str = Field(default="bbox")
    coordinates_json: str = Field(default="{}")
    created_by: Optional[int] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=_utc_now)


class DatasetValidationRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    dataset_id: int = Field(foreign_key="dataset.id", index=True)
    status: str = Field(default="passed")
    health_score: int = Field(default=100)
    total_items: int = Field(default=0)
    corrupt_count: int = Field(default=0)
    duplicate_count: int = Field(default=0)
    unlabeled_count: int = Field(default=0)
    report_json: str = Field(default="{}")
    created_at: datetime = Field(default_factory=_utc_now)
