from fastapi import APIRouter, HTTPException, status, Depends
from typing import List
from app.schemas.rubrics import SaveRubricRequest, SavedRubric, RubricSummary
from app.database.rubric_repository import rubric_repository
from app.services.rubric_templates import RUBRIC_TEMPLATES
from app.core.security import get_current_user
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/templates")
async def get_rubric_templates():
    """Get all built-in rubric templates."""
    result = {}
    for key, template in RUBRIC_TEMPLATES.items():
        result[key] = {
            "name": template["name"],
            "description": template["description"],
            "categories": [cat.model_dump() for cat in template["categories"]],
        }
    return result


@router.post("/save", status_code=status.HTTP_201_CREATED)
async def save_rubric(
    request_data: SaveRubricRequest,
    current_user: dict = Depends(get_current_user)
):
    """Save a custom evaluation rubric."""
    try:
        rubric_data = {
            "user_id": current_user["user_id"],
            "name": request_data.name,
            "description": request_data.description,
            "categories": [cat.model_dump() for cat in request_data.categories],
        }
        rubric_id = rubric_repository.save_rubric(rubric_data)
        return {"status": "success", "rubric_id": rubric_id}
    except Exception as e:
        logger.error(f"Failed to save rubric: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save rubric"
        )


@router.get("/my-rubrics", response_model=List[RubricSummary])
async def get_my_rubrics(current_user: dict = Depends(get_current_user)):
    """Get all rubrics for the current user."""
    rubrics = rubric_repository.get_rubrics_by_user(current_user["user_id"])
    return [
        RubricSummary(
            rubric_id=r["_id"],
            name=r["name"],
            description=r.get("description"),
            category_count=len(r.get("categories", [])),
            created_at=r["created_at"],
        )
        for r in rubrics
    ]


@router.get("/{rubric_id}", response_model=SavedRubric)
async def get_rubric(rubric_id: str, current_user: dict = Depends(get_current_user)):
    """Get a specific rubric by ID."""
    rubric = rubric_repository.get_rubric_by_id(rubric_id)
    if not rubric:
        raise HTTPException(status_code=404, detail="Rubric not found")
    if rubric.get("user_id") != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not authorized to view this rubric")
    return SavedRubric(
        rubric_id=rubric["_id"],
        user_id=rubric["user_id"],
        name=rubric["name"],
        description=rubric.get("description"),
        categories=rubric["categories"],
        created_at=rubric["created_at"],
        updated_at=rubric.get("updated_at"),
    )


@router.delete("/{rubric_id}")
async def delete_rubric(rubric_id: str, current_user: dict = Depends(get_current_user)):
    """Delete a custom rubric."""
    deleted = rubric_repository.delete_rubric(rubric_id, current_user["user_id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Rubric not found or not authorized")
    return {"status": "success", "message": "Rubric deleted"}
