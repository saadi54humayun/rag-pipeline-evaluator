"""Query validation utilities to prevent expensive query attacks (ReDoS, wildcards, etc.)"""
import re
from typing import Optional
import logging

logger = logging.getLogger(__name__)

# Maximum length for search queries to prevent excessive processing
MAX_SEARCH_QUERY_LENGTH = 100
MAX_FIELD_NAME_LENGTH = 50

# Regex pattern to detect dangerous regex patterns
DANGEROUS_REGEX_PATTERNS = [
    r'\.\*',           # .* wildcard
    r'\.\+',           # .+ wildcard
    r'\?\?',           # possessive quantifiers
    r'\(\?R\)',        # recursive patterns
    r'\(\?<.*>\)',     # named groups (can be expensive)
    r'\{\d{4,}\}',     # large quantifiers (e.g., {10000})
    r'\[.*-.*\]',      # character ranges (can be expensive)
]

# Compiled patterns for faster matching
COMPILED_DANGEROUS_PATTERNS = [re.compile(pattern, re.IGNORECASE) for pattern in DANGEROUS_REGEX_PATTERNS]


class QueryValidationError(ValueError):
    """Raised when query validation fails"""
    pass


def validate_search_query(query: Optional[str]) -> Optional[str]:
    """
    Validate and sanitize search query to prevent expensive query attacks.
    
    Args:
        query: Search query string
        
    Returns:
        Sanitized query or None if query is empty
        
    Raises:
        QueryValidationError: If query contains dangerous patterns or exceeds limits
    """
    if not query:
        return None
    
    # Strip whitespace
    query = query.strip()
    
    if not query:
        return None
    
    # Check length
    if len(query) > MAX_SEARCH_QUERY_LENGTH:
        raise QueryValidationError(
            f"Search query exceeds maximum length of {MAX_SEARCH_QUERY_LENGTH} characters. "
            f"Received: {len(query)} characters"
        )
    
    # Check for leading wildcards (common in expensive queries)
    if query.startswith('*') or query.startswith('%'):
        raise QueryValidationError(
            "Search queries cannot start with wildcards (* or %). "
            "Leading wildcards require full collection scans."
        )
    
    # Check for dangerous regex patterns
    for pattern in COMPILED_DANGEROUS_PATTERNS:
        if pattern.search(query):
            raise QueryValidationError(
                "Search query contains potentially dangerous regex patterns. "
                "Complex regex patterns can cause ReDoS attacks and performance issues. "
                "Please use simpler search terms."
            )
    
    logger.debug(f"Search query validated successfully: {query[:50]}...")
    return query


def validate_field_name(field_name: Optional[str]) -> Optional[str]:
    """
    Validate field names to prevent injection attacks.
    
    Args:
        field_name: Field name to validate
        
    Returns:
        Validated field name
        
    Raises:
        QueryValidationError: If field name is invalid
    """
    if not field_name:
        return None
    
    field_name = field_name.strip()
    
    if not field_name:
        return None
    
    # Check length
    if len(field_name) > MAX_FIELD_NAME_LENGTH:
        raise QueryValidationError(
            f"Field name exceeds maximum length of {MAX_FIELD_NAME_LENGTH} characters"
        )
    
    # Allow only alphanumeric, underscores, and dots (for nested fields)
    if not re.match(r'^[a-zA-Z0-9_.]+$', field_name):
        raise QueryValidationError(
            "Field names can only contain alphanumeric characters, underscores, and dots"
        )
    
    # Prevent access to system fields
    if field_name.startswith('$') or field_name.startswith('_'):
        raise QueryValidationError(
            f"Cannot query system field: {field_name}"
        )
    
    logger.debug(f"Field name validated: {field_name}")
    return field_name


def validate_sort_field(sort_field: Optional[str]) -> Optional[str]:
    """
    Validate sort field to prevent injection.
    
    Args:
        sort_field: Sort field name
        
    Returns:
        Validated sort field
        
    Raises:
        QueryValidationError: If sort field is invalid
    """
    if not sort_field:
        return None
    
    sort_field = sort_field.strip()
    
    if not sort_field:
        return None
    
    # Remove sort direction if present (+ or -)
    if sort_field.startswith('+') or sort_field.startswith('-'):
        sort_field = sort_field[1:]
    
    return validate_field_name(sort_field)


def validate_limit(limit: int, max_limit: int = 1000, default_limit: int = 100) -> int:
    """
    Validate pagination limit.
    
    Args:
        limit: Requested limit
        max_limit: Maximum allowed limit
        default_limit: Default limit if invalid
        
    Returns:
        Validated limit
    """
    if limit < 1:
        return default_limit
    if limit > max_limit:
        return max_limit
    return limit


def validate_skip(skip: int) -> int:
    """
    Validate pagination skip/offset.
    
    Args:
        skip: Number of documents to skip
        
    Returns:
        Validated skip value
    """
    if skip < 0:
        return 0
    return skip
