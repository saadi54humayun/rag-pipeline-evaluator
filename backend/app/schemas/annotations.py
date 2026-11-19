from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime


class ChunkAnnotation(BaseModel):
    """Annotation for a single retrieved chunk."""
    chunk_number: int = Field(..., ge=1)
    chunk_text: str = Field(..., min_length=1)
    relevance: str = Field(..., description="'relevant', 'partially_relevant', or 'irrelevant'")
    notes: Optional[str] = Field(None, max_length=500)
    tags: Optional[List[str]] = None


class RecalculateMetricsRequest(BaseModel):
    """Request to recalculate retrieval metrics using annotations as ground truth."""
    query: str = Field(..., min_length=1, max_length=1_000)
    k: int = Field(default=10, ge=1, le=100)
    original_chunks_analysis: List[Dict[str, Any]] = Field(..., description="Original per-chunk analysis from retrieval eval")
    annotations: List[ChunkAnnotation] = Field(..., min_length=1)
    chunks_with_scores: Optional[List[Dict[str, Any]]] = Field(None, description="Scored chunks for NDCG/MRR/Hit Rate")


class RecalculateMetricsResponse(BaseModel):
    """Response with recalculated metrics based on annotations."""
    status: str
    original_metrics: Dict[str, Any]
    recalculated_metrics: Dict[str, Any]
    deltas: Dict[str, float]
    annotation_count: int
    error: Optional[str] = None


class SaveAnnotationDatasetRequest(BaseModel):
    """Request to save an annotation dataset for reuse."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    query: str = Field(..., min_length=1, max_length=1_000)
    annotations: List[ChunkAnnotation] = Field(..., min_length=1)


class AnnotationDatasetSummary(BaseModel):
    """Lightweight summary for list endpoints."""
    dataset_id: str
    name: str
    description: Optional[str] = None
    query: str
    annotation_count: int
    created_at: datetime


class SavedAnnotationDataset(BaseModel):
    """Full annotation dataset with metadata."""
    dataset_id: str
    user_id: str
    name: str
    description: Optional[str] = None
    query: str
    annotations: List[ChunkAnnotation]
    created_at: datetime
