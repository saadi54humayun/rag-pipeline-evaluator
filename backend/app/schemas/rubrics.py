from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


class RubricCategory(BaseModel):
    """A single evaluation category within a rubric."""
    name: str = Field(..., min_length=1, max_length=50, description="Category name, e.g. 'faithful'")
    description: str = Field(..., min_length=1, max_length=300, description="What this category means")
    is_positive: bool = Field(default=True, description="True if this category indicates good output quality")


class SaveRubricRequest(BaseModel):
    """Request to save a custom rubric."""
    name: str = Field(..., min_length=1, max_length=100, description="Rubric name")
    description: Optional[str] = Field(None, max_length=500)
    categories: List[RubricCategory] = Field(..., min_length=2, max_length=20)

    class Config:
        json_schema_extra = {
            "example": {
                "name": "Medical Rubric",
                "description": "Evaluation rubric for medical RAG outputs",
                "categories": [
                    {"name": "medically_accurate", "description": "Claim is medically correct and supported by context", "is_positive": True},
                    {"name": "properly_cited", "description": "Claim references specific evidence from the context", "is_positive": True},
                    {"name": "medically_inaccurate", "description": "Claim contains medical errors or contradicts context", "is_positive": False},
                    {"name": "potentially_harmful", "description": "Claim could lead to harmful medical decisions", "is_positive": False},
                ]
            }
        }


class SavedRubric(BaseModel):
    """A saved rubric with metadata."""
    rubric_id: str
    user_id: str
    name: str
    description: Optional[str] = None
    categories: List[RubricCategory]
    created_at: datetime
    updated_at: Optional[datetime] = None


class RubricSummary(BaseModel):
    """Lightweight rubric summary for list endpoints."""
    rubric_id: str
    name: str
    description: Optional[str] = None
    category_count: int
    created_at: datetime
