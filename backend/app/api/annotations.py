from fastapi import APIRouter, HTTPException, status, Depends
from typing import List
from app.schemas.annotations import (
    RecalculateMetricsRequest,
    RecalculateMetricsResponse,
    SaveAnnotationDatasetRequest,
    AnnotationDatasetSummary,
    SavedAnnotationDataset,
)
from app.database.annotation_repository import annotation_repository
from app.services.retrieval_evaluation_service import retrieval_evaluation_service
from app.core.security import get_current_user
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/recalculate", response_model=RecalculateMetricsResponse)
async def recalculate_metrics(request_data: RecalculateMetricsRequest, current_user: dict = Depends(get_current_user)):
    """Recalculate retrieval metrics using user-provided annotations as ground truth."""
    try:
        result = retrieval_evaluation_service.recalculate_metrics_with_annotations(
            query=request_data.query,
            k=request_data.k,
            original_chunks_analysis=request_data.original_chunks_analysis,
            annotations=request_data.annotations,
            chunks_with_scores=request_data.chunks_with_scores,
        )
        return result
    except Exception as e:
        logger.error(f"Failed to recalculate metrics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to recalculate metrics"
        )


@router.post("/datasets/save", status_code=status.HTTP_201_CREATED)
async def save_annotation_dataset(
    request_data: SaveAnnotationDatasetRequest,
    current_user: dict = Depends(get_current_user)
):
    """Save an annotation dataset for reuse."""
    try:
        dataset_data = {
            "user_id": current_user["user_id"],
            "name": request_data.name,
            "description": request_data.description,
            "query": request_data.query,
            "annotations": [a.model_dump() for a in request_data.annotations],
        }
        dataset_id = annotation_repository.save_dataset(dataset_data)
        return {"status": "success", "dataset_id": dataset_id}
    except Exception as e:
        logger.error(f"Failed to save annotation dataset: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save annotation dataset"
        )


@router.get("/datasets/list", response_model=List[AnnotationDatasetSummary])
async def list_annotation_datasets(current_user: dict = Depends(get_current_user)):
    """List all annotation datasets for the current user."""
    datasets = annotation_repository.get_datasets_by_user(current_user["user_id"])
    return [
        AnnotationDatasetSummary(
            dataset_id=d["_id"],
            name=d["name"],
            description=d.get("description"),
            query=d["query"],
            annotation_count=len(d.get("annotations", [])),
            created_at=d["created_at"],
        )
        for d in datasets
    ]


@router.get("/datasets/{dataset_id}", response_model=SavedAnnotationDataset)
async def get_annotation_dataset(dataset_id: str, current_user: dict = Depends(get_current_user)):
    """Get a specific annotation dataset."""
    dataset = annotation_repository.get_dataset_by_id(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Annotation dataset not found")
    if dataset.get("user_id") != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not authorized to view this dataset")
    return SavedAnnotationDataset(
        dataset_id=dataset["_id"],
        user_id=dataset["user_id"],
        name=dataset["name"],
        description=dataset.get("description"),
        query=dataset["query"],
        annotations=dataset["annotations"],
        created_at=dataset["created_at"],
    )


@router.delete("/datasets/{dataset_id}")
async def delete_annotation_dataset(dataset_id: str, current_user: dict = Depends(get_current_user)):
    """Delete an annotation dataset."""
    deleted = annotation_repository.delete_dataset(dataset_id, current_user["user_id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Dataset not found or not authorized")
    return {"status": "success", "message": "Annotation dataset deleted"}


@router.post("/datasets/{dataset_id}/apply")
async def apply_annotation_dataset(dataset_id: str, current_user: dict = Depends(get_current_user)):
    """Load an annotation dataset and return its annotations for applying to current chunks."""
    dataset = annotation_repository.get_dataset_by_id(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Annotation dataset not found")
    if dataset.get("user_id") != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not authorized")
    return {
        "status": "success",
        "query": dataset["query"],
        "annotations": dataset["annotations"],
    }
