from typing import List, Optional, Dict, Any
from bson import ObjectId
from datetime import datetime, timezone
from app.database.connection import db_manager
import logging

logger = logging.getLogger(__name__)


class RubricRepository:
    """Repository for custom evaluation rubric database operations."""

    def _get_collection(self):
        if not db_manager.is_connected():
            raise RuntimeError("Database not connected")
        return db_manager.get_database()["evaluation_rubrics"]

    def save_rubric(self, rubric_data: Dict[str, Any]) -> str:
        try:
            collection = self._get_collection()
            rubric_data["created_at"] = datetime.now(timezone.utc)
            result = collection.insert_one(rubric_data)
            logger.info(f"Rubric saved with ID: {result.inserted_id}")
            return str(result.inserted_id)
        except Exception as e:
            logger.error(f"Failed to save rubric: {e}")
            raise

    def get_rubric_by_id(self, rubric_id: str) -> Optional[Dict[str, Any]]:
        try:
            collection = self._get_collection()
            rubric = collection.find_one({"_id": ObjectId(rubric_id)})
            if rubric:
                rubric["_id"] = str(rubric["_id"])
            return rubric
        except Exception as e:
            logger.error(f"Failed to get rubric {rubric_id}: {e}")
            return None

    def get_rubrics_by_user(self, user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        try:
            collection = self._get_collection()
            cursor = collection.find(
                {"user_id": user_id}
            ).sort("created_at", -1).limit(limit)
            rubrics = []
            for rubric in cursor:
                rubric["_id"] = str(rubric["_id"])
                rubrics.append(rubric)
            return rubrics
        except Exception as e:
            logger.error(f"Failed to get rubrics for user {user_id}: {e}")
            return []

    def delete_rubric(self, rubric_id: str, user_id: str) -> bool:
        try:
            collection = self._get_collection()
            result = collection.delete_one({
                "_id": ObjectId(rubric_id),
                "user_id": user_id
            })
            if result.deleted_count > 0:
                logger.info(f"Rubric {rubric_id} deleted")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete rubric {rubric_id}: {e}")
            return False


rubric_repository = RubricRepository()
