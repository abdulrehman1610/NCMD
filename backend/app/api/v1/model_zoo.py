"""Model Zoo catalog and training presets endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter

from app.services import model_zoo_service

router = APIRouter(prefix="/model-zoo", tags=["model-zoo"])


@router.get("")
def list_model_zoo(
    task: Optional[str] = None,
    framework: Optional[str] = None,
    dataset_type: Optional[str] = None,
) -> dict[str, object]:
    models = model_zoo_service.list_models(
        task=task,
        framework=framework,
        dataset_type=dataset_type,
    )
    return {
        "count": len(models),
        "models": models,
        "presets": model_zoo_service.list_presets(),
    }


@router.get("/presets")
def get_training_presets() -> dict[str, object]:
    return model_zoo_service.list_presets()
