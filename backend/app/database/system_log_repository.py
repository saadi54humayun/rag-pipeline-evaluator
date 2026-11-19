from typing import List, Optional, Dict, Any
from bson import ObjectId
from datetime import datetime, timedelta, timezone
from app.database.connection import db_manager
from app.utils.query_validation import validate_search_query, QueryValidationError
import re
import logging

logger = logging.getLogger(__name__)

# MongoDB query operators
REGEX_OPERATOR = "$regex"
REGEX_OPTIONS = "$options"
MATCH_OPERATOR = "$match"
GROUP_OPERATOR = "$group"


class SystemLogRepository:
    """Repository for system log database operations"""
    
    def __init__(self):
        """Initialize repository"""
        pass
    
    def _get_collection(self):
        """Get the system logs collection"""
        if not db_manager.is_connected():
            raise RuntimeError("Database not connected")
        return db_manager.get_database()["system_logs"]
    
    def log_action(self, log_data: Dict[str, Any]) -> str:
        """
        Create a new log entry
        
        Args:
            log_data: Dictionary containing log information
            
        Returns:
            Log entry ID
        """
        try:
            collection = self._get_collection()
            
            # Ensure timestamp exists
            if 'timestamp' not in log_data:
                log_data['timestamp'] = datetime.now(timezone.utc)
            
            result = collection.insert_one(log_data)
            return str(result.inserted_id)
        except Exception as e:
            logger.error(f"Failed to create log entry: {e}")
            # Don't raise - logging failures shouldn't break the app
            return ""
    
    def _build_search_filter(self, search_query: str) -> Optional[Dict[str, Any]]:
        """Build search filter for text search in logs"""
        try:
            validated_query = validate_search_query(search_query)
            if validated_query:
                search_term = validated_query.lower()
                return {
                    "$or": [
                        {"username": {REGEX_OPERATOR: re.escape(search_term), REGEX_OPTIONS: "i"}},
                        {"action": {REGEX_OPERATOR: re.escape(search_term), REGEX_OPTIONS: "i"}},
                        {"endpoint": {REGEX_OPERATOR: re.escape(search_term), REGEX_OPTIONS: "i"}},
                        {"error_message": {REGEX_OPERATOR: re.escape(search_term), REGEX_OPTIONS: "i"}}
                    ]
                }
        except QueryValidationError as e:
            logger.warning(f"Invalid search query rejected: {e}")
        return None
    
    def get_logs(
        self,
        limit: int = 100,
        skip: int = 0,
        user_id: Optional[str] = None,
        action: Optional[str] = None,
        status: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        search_query: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get system logs with filtering
        
        Args:
            limit: Maximum number of logs to return
            skip: Number of logs to skip (pagination)
            user_id: Filter by user ID
            action: Filter by action type
            status: Filter by status (SUCCESS, FAILURE, WARNING)
            start_date: Filter logs after this date
            end_date: Filter logs before this date
            search_query: Search in username, action, endpoint, error_message
            
        Returns:
            List of log entries
        """
        try:
            collection = self._get_collection()
            query = {}
            
            # Simple field filters
            if user_id:
                query["user_id"] = user_id
            if action:
                query["action"] = action
            if status:
                query["status"] = status
            
            # Date range filter
            if start_date or end_date:
                query["timestamp"] = {}
                if start_date:
                    query["timestamp"]["$gte"] = start_date
                if end_date:
                    query["timestamp"]["$lte"] = end_date
            
            # Text search filter
            if search_query:
                search_filter = self._build_search_filter(search_query)
                if search_filter:
                    query.update(search_filter)
            
            # Execute query
            logs = list(
                collection.find(query)
                .sort("timestamp", -1)
                .skip(skip)
                .limit(limit)
            )
            
            # Convert ObjectId to string
            for log in logs:
                log["_id"] = str(log["_id"])
            
            return logs
            
        except Exception as e:
            logger.error(f"Failed to get logs: {e}")
            return []
    
    def get_statistics(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Get aggregated statistics about system usage
        
        Args:
            start_date: Start of date range
            end_date: End of date range
            
        Returns:
            Dictionary with statistics
        """
        try:
            collection = self._get_collection()
            
            # Default to last 30 days if no dates provided
            if not start_date:
                start_date = datetime.now(timezone.utc) - timedelta(days=30)
            if not end_date:
                end_date = datetime.now(timezone.utc)
            
            # Build match query
            match_query = {
                "timestamp": {
                    "$gte": start_date,
                    "$lte": end_date
                }
            }
            
            # Total logs
            total_logs = collection.count_documents(match_query)
            
            # Count by status
            status_pipeline = [
                {MATCH_OPERATOR: match_query},
                {GROUP_OPERATOR: {"_id": "$status", "count": {"$sum": 1}}}
            ]
            status_counts = {item["_id"]: item["count"] for item in collection.aggregate(status_pipeline)}
            
            # Count by action
            action_pipeline = [
                {MATCH_OPERATOR: match_query},
                {GROUP_OPERATOR: {"_id": "$action", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}},
                {"$limit": 10}
            ]
            top_actions = list(collection.aggregate(action_pipeline))
            
            # Count unique users
            unique_users = len(collection.distinct("user_id", match_query))
            
            # Average response time
            avg_duration_pipeline = [
                {MATCH_OPERATOR: {**match_query, "duration_ms": {"$exists": True, "$ne": None}}},
                {GROUP_OPERATOR: {"_id": None, "avg_duration": {"$avg": "$duration_ms"}}}
            ]
            avg_duration_result = list(collection.aggregate(avg_duration_pipeline))
            avg_duration = avg_duration_result[0]["avg_duration"] if avg_duration_result else 0
            
            # Daily activity (last 7 days)
            daily_pipeline = [
                {MATCH_OPERATOR: match_query},
                {
                    GROUP_OPERATOR: {
                        "_id": {
                            "$dateToString": {"format": "%Y-%m-%d", "date": "$timestamp"}
                        },
                        "count": {"$sum": 1}
                    }
                },
                {"$sort": {"_id": 1}},
                {"$limit": 7}
            ]
            daily_activity = list(collection.aggregate(daily_pipeline))
            
            return {
                "total_logs": total_logs,
                "success_count": status_counts.get("SUCCESS", 0),
                "failure_count": status_counts.get("FAILURE", 0),
                "warning_count": status_counts.get("WARNING", 0),
                "unique_users": unique_users,
                "avg_response_time_ms": round(avg_duration, 2),
                "top_actions": [{"action": item["_id"], "count": item["count"]} for item in top_actions],
                "daily_activity": [{"date": item["_id"], "count": item["count"]} for item in daily_activity],
                "date_range": {
                    "start": start_date.isoformat(),
                    "end": end_date.isoformat()
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to get statistics: {e}")
            return {}
    
    def delete_old_logs(self, days: int = 90) -> int:
        """
        Delete logs older than specified days
        
        Args:
            days: Number of days to keep
            
        Returns:
            Number of logs deleted
        """
        try:
            collection = self._get_collection()
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
            
            result = collection.delete_many({"timestamp": {"$lt": cutoff_date}})
            deleted_count = result.deleted_count
            
            if deleted_count > 0:
                logger.info(f"Deleted {deleted_count} old log entries")
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Failed to delete old logs: {e}")
            return 0


# Global repository instance
system_log_repository = SystemLogRepository()
