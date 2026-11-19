from typing import List, Optional, Dict, Any
from bson import ObjectId
from datetime import datetime
from app.database.connection import db_manager
from app.utils.query_validation import validate_search_query, QueryValidationError
import re
import logging

logger = logging.getLogger(__name__)


class EvaluationReportRepository:
    """Repository for evaluation report database operations"""
    
    def __init__(self):
        """Initialize repository"""
        pass
    
    def _get_collection(self):
        """Get the reports collection"""
        if not db_manager.is_connected():
            raise RuntimeError("Database not connected")
        return db_manager.get_database()["evaluation_reports"]
    
    def save_report(self, report_data: Dict[str, Any]) -> str:
        """Save a new evaluation report"""
        try:
            collection = self._get_collection()
            result = collection.insert_one(report_data)
            logger.info(f"Report saved with ID: {result.inserted_id}")
            return str(result.inserted_id)
        except Exception as e:
            logger.error(f"Failed to save report: {e}")
            raise
    
    def get_report_by_id(self, report_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific report by ID"""
        try:
            collection = self._get_collection()
            report = collection.find_one({"_id": ObjectId(report_id)})
            if report:
                report["_id"] = str(report["_id"])
            return report
        except Exception as e:
            logger.error(f"Failed to get report {report_id}: {e}")
            return None
    
    def get_reports_by_user(
        self, 
        user_id: str, 
        limit: int = 50,
        skip: int = 0,
        tags: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Get all reports for a user with optional filtering"""
        try:
            collection = self._get_collection()
            
            # Build query
            query = {"user_id": user_id}
            if tags:
                query["tags"] = {"$in": tags}
            
            # Execute query
            reports = list(
                collection.find(query)
                .sort("created_at", -1)
                .skip(skip)
                .limit(limit)
            )
            
            # Convert ObjectId to string
            for report in reports:
                report["_id"] = str(report["_id"])
            
            logger.info(f"Retrieved {len(reports)} reports for user {user_id}")
            return reports
            
        except Exception as e:
            logger.error(f"Failed to get reports for user {user_id}: {e}")
            return []
    
    def update_report(
        self, 
        report_id: str, 
        update_data: Dict[str, Any]
    ) -> bool:
        """Update report metadata (name, tags, notes)"""
        try:
            collection = self._get_collection()
            
            # Remove None values
            update_data = {k: v for k, v in update_data.items() if v is not None}
            
            if not update_data:
                return True
            
            result = collection.update_one(
                {"_id": ObjectId(report_id)},
                {"$set": update_data}
            )
            
            success = result.modified_count > 0
            if success:
                logger.info(f"Updated report {report_id}")
            return success
            
        except Exception as e:
            logger.error(f"Failed to update report {report_id}: {e}")
            return False
    
    def delete_report(self, report_id: str, user_id: str) -> bool:
        """Delete a report (only if owned by user)"""
        try:
            collection = self._get_collection()
            result = collection.delete_one({
                "_id": ObjectId(report_id),
                "user_id": user_id  # Ensure user owns the report
            })
            
            success = result.deleted_count > 0
            if success:
                logger.info(f"Deleted report {report_id}")
            return success
            
        except Exception as e:
            logger.error(f"Failed to delete report {report_id}: {e}")
            return False
    
    def count_user_reports(self, user_id: str) -> int:
        """Count total reports for a user"""
        try:
            collection = self._get_collection()
            return collection.count_documents({"user_id": user_id})
        except Exception as e:
            logger.error(f"Failed to count reports for user {user_id}: {e}")
            return 0
    
    def toggle_bookmark(self, report_id: str, user_id: str, is_bookmarked: bool) -> bool:
        """Toggle bookmark status for a report"""
        try:
            collection = self._get_collection()
            
            result = collection.update_one(
                {
                    "_id": ObjectId(report_id),
                    "user_id": user_id  # Ensure user owns the report
                },
                {"$set": {"is_bookmarked": is_bookmarked}}
            )
            
            # Check if document was found and matched, even if not modified
            success = result.matched_count > 0
            if success:
                action = "bookmarked" if is_bookmarked else "unbookmarked"
                logger.info(f"Report {report_id} {action} (modified: {result.modified_count})")
            else:
                logger.warning(f"Report {report_id} not found or user {user_id} doesn't own it")
            return success
            
        except Exception as e:
            logger.error(f"Failed to toggle bookmark for report {report_id}: {e}")
            return False
    
    def get_bookmarked_reports(
        self, 
        user_id: str, 
        limit: int = 50,
        skip: int = 0
    ) -> List[Dict[str, Any]]:
        """Get all bookmarked reports for a user"""
        try:
            collection = self._get_collection()
            
            # Query for bookmarked reports only
            reports = list(
                collection.find({
                    "user_id": user_id,
                    "is_bookmarked": True
                })
                .sort("created_at", -1)
                .skip(skip)
                .limit(limit)
            )
            
            # Convert ObjectId to string
            for report in reports:
                report["_id"] = str(report["_id"])
            
            logger.info(f"Retrieved {len(reports)} bookmarked reports for user {user_id}")
            return reports
            
        except Exception as e:
            logger.error(f"Failed to get bookmarked reports for user {user_id}: {e}")
            return []
    
    def _build_search_filter(self, search_query: str) -> Optional[Dict[str, Any]]:
        """Build search filter for text search"""
        try:
            validated_query = validate_search_query(search_query)
            if validated_query:
                escaped_query = re.escape(validated_query)
                search_regex = {"$regex": escaped_query, "$options": "i"}
                return {
                    "$or": [
                        {"report_name": search_regex},
                        {"query": search_regex},
                        {"notes": search_regex},
                        {"llm_output": search_regex}
                    ]
                }
        except QueryValidationError as e:
            logger.warning(f"Invalid search query rejected: {e}")
        return None
    
    def _build_date_filter(self, start_date: Optional[datetime], end_date: Optional[datetime]) -> Optional[Dict[str, Any]]:
        """Build date range filter"""
        if not start_date and not end_date:
            return None
        
        date_filter = {}
        if start_date:
            date_filter["$gte"] = start_date
        if end_date:
            date_filter["$lte"] = end_date
        return date_filter
    
    def _build_metrics_filter(self, query: Dict[str, Any], min_faithfulness: Optional[float], max_hallucination: Optional[float]) -> None:
        """Build metrics filter in place"""
        if min_faithfulness is not None:
            query["aggregate_metrics.faithfulness_rate"] = {"$gte": min_faithfulness}
        
        if max_hallucination is not None:
            query["aggregate_metrics.hallucination_rate"] = {"$lte": max_hallucination}
    
    def search_and_filter_reports(
        self,
        user_id: str,
        search_query: Optional[str] = None,
        tags: Optional[List[str]] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        min_faithfulness: Optional[float] = None,
        max_hallucination: Optional[float] = None,
        limit: int = 50,
        skip: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Search and filter reports with multiple criteria
        
        Args:
            user_id: User ID to filter by
            search_query: Keyword to search in report_name, query, notes
            tags: List of tags to filter by
            start_date: Filter reports created after this date
            end_date: Filter reports created before this date
            min_faithfulness: Minimum faithfulness rate (0-1)
            max_hallucination: Maximum hallucination rate (0-1)
            limit: Maximum number of results
            skip: Number of results to skip (pagination)
        """
        try:
            collection = self._get_collection()
            query = {"user_id": user_id}
            
            # Apply search filter
            if search_query:
                search_filter = self._build_search_filter(search_query)
                if search_filter:
                    query.update(search_filter)
            
            # Apply tags filter
            if tags and len(tags) > 0:
                query["tags"] = {"$in": tags}
            
            # Apply date filter
            date_filter = self._build_date_filter(start_date, end_date)
            if date_filter:
                query["created_at"] = date_filter
            
            # Apply metrics filter
            self._build_metrics_filter(query, min_faithfulness, max_hallucination)
            
            # Execute query
            reports = list(
                collection.find(query)
                .sort("created_at", -1)
                .skip(skip)
                .limit(limit)
            )
            
            # Convert ObjectId to string
            for report in reports:
                report["_id"] = str(report["_id"])
            
            logger.info(f"Found {len(reports)} reports matching search/filter criteria for user {user_id}")
            return reports
            
        except Exception as e:
            logger.error(f"Failed to search/filter reports for user {user_id}: {e}")
            return []


# Global repository instance
evaluation_report_repository = EvaluationReportRepository()
