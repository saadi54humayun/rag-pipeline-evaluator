from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional


class RAGConfig(BaseModel):
    """Configuration for a single RAG pipeline in an A/B test."""
    label: str = Field(default="Config", description="User-friendly label, e.g. 'Config A'")
    rag_source: str = Field(..., description="'hybrid', 'bioragent', or a local RAG ID")
    top_k: int = Field(default=5, ge=1, le=100)
    alpha: float = Field(default=0.6, ge=0.0, le=1.0, description="BM25/dense weighting for hybrid RAG")


class ABTestRequest(BaseModel):
    """Request model for A/B comparison."""
    query: str = Field(..., min_length=1, max_length=1_000)
    config_a: RAGConfig
    config_b: RAGConfig
    run_generation: bool = Field(default=True, description="Also run faithfulness evaluation on both configs")
    k: int = Field(default=10, ge=1, le=100, description="Top-K for retrieval metrics")

    class Config:
        json_schema_extra = {
            "example": {
                "query": "What are the symptoms of diabetes?",
                "config_a": {"label": "Hybrid (alpha=0.6)", "rag_source": "hybrid", "top_k": 5, "alpha": 0.6},
                "config_b": {"label": "Hybrid (alpha=0.3)", "rag_source": "hybrid", "top_k": 5, "alpha": 0.3},
                "run_generation": True,
                "k": 10
            }
        }


class SingleConfigResult(BaseModel):
    """Result from evaluating a single RAG config."""
    config: RAGConfig
    retrieval_metrics: Optional[Dict[str, Any]] = None
    generation_metrics: Optional[Dict[str, Any]] = None
    sentence_evaluations: Optional[List[Dict[str, Any]]] = None
    retrieved_chunks: Optional[List[str]] = None
    retrieved_chunks_analysis: Optional[List[Dict[str, Any]]] = None
    llm_answer: Optional[str] = None
    context: Optional[str] = None
    cost_estimate: Optional[Dict[str, Any]] = None


class DeltaEntry(BaseModel):
    """Delta between two config metrics."""
    metric: str
    config_a_value: Optional[float] = None
    config_b_value: Optional[float] = None
    delta: Optional[float] = None
    winner: Optional[str] = None  # "config_a", "config_b", or "tie"


class ABTestResponse(BaseModel):
    """Response model for A/B comparison."""
    status: str
    query: Optional[str] = None
    config_a_result: Optional[SingleConfigResult] = None
    config_b_result: Optional[SingleConfigResult] = None
    delta_summary: Optional[List[DeltaEntry]] = None
    total_cost_estimate: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
