"""Dataset, label schema, and annotation API schemas."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

GeometryType = Literal["bbox", "polygon", "mask", "keypoint", "ocr", "classification"]
TaskType = Literal["detection", "classification", "segmentation", "keypoint", "ocr", "tabular", "audio", "nlp"]
DatasetFormatType = Literal["image", "video", "csv", "audio", "text"]


class DatasetCreate(BaseModel):
    name: str
    source: str
    format: DatasetFormatType = "image"


class LabelSchemaCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str = "#4f8cff"
    task_type: TaskType = "detection"


class AnnotationCreate(BaseModel):
    item_id: Optional[int] = None
    label: str = Field(min_length=1, max_length=80)
    geometry_type: GeometryType = "bbox"
    coordinates_json: str = "{}"


class AnnotationUpdate(BaseModel):
    label: Optional[str] = Field(default=None, min_length=1, max_length=80)
    geometry_type: Optional[GeometryType] = None
    coordinates_json: Optional[str] = None


class AutoLabelRequest(BaseModel):
    default_label: str = "object"
    confidence_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    overwrite_existing: bool = False
