from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional, Union


class RetrievalEvaluationRequest(BaseModel):
    """Request model for retrieval evaluation"""
    query: str = Field(..., description="The original user query", min_length=1, max_length=1_000)
    # Context may be empty when we want the server to scrape BioRAGent itself.
    context: str = Field("", description="The retrieved context with chunks separated by newlines", max_length=50_000)
    rag_source: Optional[str] = Field(
        default="hybrid",
        description="Which RAG source to scrape from: 'hybrid' (local), 'bioragent', or None for manual context"
    )
    rag_index_access: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Access information for the RAG's vector database/index (e.g., API endpoint, credentials)"
    )
    k: int = Field(default=10, description="Number of top chunks to evaluate (Top-K)", ge=1, le=100)
    # Optional scored chunks from hybrid RAG – enables NDCG, MRR, Hit Rate, and context sensitivity.
    # max_length=50 caps the list at 50 chunks; each chunk's text is capped at 5 000 chars
    # inside the service before prompt interpolation (LLM10:2025).
    chunks_with_scores: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        max_length=50,
        description="Ordered list of chunk dicts with 'chunk', 'combined_score', 'bm25_score', 'dense_score'"
    )
    # Independent corpus used to source ground-truth candidates. Breaks the
    # ``ground_truth ⊆ what-the-RAG-can-find`` loop so that chunks the RAG
    # fails to surface can still appear in the denominator of Recall@K.
    # Accepts either a raw document blob (auto-chunked) or a pre-chunked list.
    corpus_source: Optional[Union[str, List[str]]] = Field(
        default=None,
        description="Raw corpus text or list of pre-chunked passages to use as an independent ground-truth source"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "query": "What is machine learning?",
                "context": "Machine learning is a subset of AI that enables systems to learn from data.\nNeural networks are a key component of deep learning.\nSupervised learning uses labeled data for training.",
                "k": 10
            }
        }


class QueryVariation(BaseModel):
    """Model for query variations"""
    original_query: str
    variations: List[str]


class GroundTruthChunk(BaseModel):
    """Model for a ground truth chunk"""
    chunk_text: str
    relevance_score: float
    source_queries: List[str]  # Which queries retrieved this chunk
    llm_verification: bool  # Whether LLM verified relevance
    verification_justification: Optional[str] = None
    # Where this candidate came from: "rag" (the RAG under test, including its
    # variation retrievals) or "corpus" (the independent BM25 retriever over
    # the user-supplied corpus). Chunks marked "corpus" that are not also
    # present in the RAG top-K represent systemic retrieval misses.
    origin: Optional[str] = Field(
        default=None,
        description="Provenance of this ground-truth candidate: 'rag', 'corpus', or 'both'"
    )


class NoiseMetrics(BaseModel):
    """Aggregate noise metrics for the retrieval results"""
    noise_rate: float = Field(..., description="Fraction of retrieved chunks that are noise (0.0-1.0)")
    signal_to_noise_ratio: float = Field(..., description="Ratio of relevant to noise chunks (higher is better; capped at 99.0 when noise=0)")
    noise_distribution: Dict[str, int] = Field(..., description="Count of each noise type e.g. {'off_topic': 2, 'redundant': 1}")
    noise_distribution_pct: Dict[str, float] = Field(..., description="Percentage of each noise type among all noise chunks")
    total_noise_chunks: int = Field(..., description="Total number of noise chunks")
    total_signal_chunks: int = Field(..., description="Total number of relevant/signal chunks")


class RetrievalMetrics(BaseModel):
    """Model for retrieval evaluation metrics"""
    recall_at_k: float = Field(..., description="Recall@K: Proportion of relevant chunks found")
    precision_at_k: float = Field(..., description="Precision@K: Proportion of retrieved chunks that are relevant")
    k: int = Field(..., description="The K value used for evaluation")
    relevant_chunks_found: int = Field(..., description="Number of relevant chunks in top-K results")
    total_ground_truth_chunks: int = Field(..., description="Total relevant chunks in ground truth collection")
    total_retrieved_chunks: int = Field(..., description="Total chunks retrieved by original query")
    # Score-based metrics (populated when chunks_with_scores are provided)
    ndcg_at_k: Optional[float] = Field(None, description="NDCG@K: Normalised Discounted Cumulative Gain")
    mrr: Optional[float] = Field(None, description="MRR: Mean Reciprocal Rank of first relevant chunk")
    hit_rate: Optional[float] = Field(None, description="Hit Rate: 1 if any relevant chunk in top-K, else 0")
    # Noise detection metrics
    noise_metrics: Optional[NoiseMetrics] = Field(None, description="Noise detection metrics for retrieved chunks")


class RetrievalEvaluationResponse(BaseModel):
    """Response model for retrieval evaluation"""
    status: str
    metrics: Optional[RetrievalMetrics] = None
    query_variations: Optional[QueryVariation] = None
    ground_truth_collection: Optional[List[GroundTruthChunk]] = None
    retrieved_chunks_analysis: Optional[List[Dict[str, Any]]] = None
    cost_estimate: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    processing_details: Optional[Dict[str, Any]] = None
    # Non-fatal warnings about the reliability of the computed metrics —
    # e.g. ``recall_bounded_by_input`` when neither ``rag_source`` nor
    # ``corpus_source`` was supplied so Recall@K is mechanically inflated.
    coverage_warnings: Optional[List[str]] = None


class SaveRetrievalEvaluationRequest(BaseModel):
    """Request to save a Retrieval evaluation report"""
    report_name: str = Field(..., description="Name for the report", min_length=1, max_length=200)
    query: str
    metrics: Dict[str, Any]
    ground_truth_collection: List[Dict[str, Any]]
    retrieved_chunks_analysis: List[Dict[str, Any]]
    query_variations: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = Field(default=[], description="Tags for categorizing the report")
    notes: Optional[str] = Field(default="", description="Optional notes")


class SaveRetrievalEvaluationResponse(BaseModel):
    """Response after saving a Retrieval evaluation report"""
    report_id: str
    message: str
    created_at: Any
