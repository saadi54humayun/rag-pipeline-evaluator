from typing import List, Optional, Dict, Any
from bson import ObjectId
from datetime import datetime, timezone
from app.database.connection import db_manager
import logging

logger = logging.getLogger(__name__)


class AnnotationRepository:
    """Repository for annotation dataset database operations."""

    def _get_collection(self):
        if not db_manager.is_connected():
            raise RuntimeError("Database not connected")
        return db_manager.get_database()["annotation_datasets"]

    def save_dataset(self, dataset_data: Dict[str, Any]) -> str:
        try:
            collection = self._get_collection()
            dataset_data["created_at"] = datetime.now(timezone.utc)
            result = collection.insert_one(dataset_data)
            logger.info(f"Annotation dataset saved with ID: {result.inserted_id}")
            return str(result.inserted_id)
        except Exception as e:
            logger.error(f"Failed to save annotation dataset: {e}")
            raise

    def get_dataset_by_id(self, dataset_id: str) -> Optional[Dict[str, Any]]:
        try:
            collection = self._get_collection()
            dataset = collection.find_one({"_id": ObjectId(dataset_id)})
            if dataset:
                dataset["_id"] = str(dataset["_id"])
            return dataset
        except Exception as e:
            logger.error(f"Failed to get annotation dataset {dataset_id}: {e}")
            return None

    def get_datasets_by_user(self, user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        try:
            collection = self._get_collection()
            cursor = collection.find(
                {"user_id": user_id}
            ).sort("created_at", -1).limit(limit)
            datasets = []
            for dataset in cursor:
                dataset["_id"] = str(dataset["_id"])
                datasets.append(dataset)
            return datasets
        except Exception as e:
            logger.error(f"Failed to get annotation datasets for user {user_id}: {e}")
            return []

    def delete_dataset(self, dataset_id: str, user_id: str) -> bool:
        try:
            collection = self._get_collection()
            result = collection.delete_one({
                "_id": ObjectId(dataset_id),
                "user_id": user_id
            })
            if result.deleted_count > 0:
                logger.info(f"Annotation dataset {dataset_id} deleted")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete annotation dataset {dataset_id}: {e}")
            return False


annotation_repository = AnnotationRepository()
