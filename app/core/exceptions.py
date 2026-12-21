from typing import Any, Dict, Optional


class AppException(Exception):
    """Base exception for application errors."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class EntityNotFoundException(AppException):
    def __init__(self, entity_name: str, entity_id: Any):
        super().__init__(
            message=f"{entity_name} '{entity_id}' no fue encontrado.",
            status_code=404,
            details={"entity": entity_name, "id": str(entity_id)},
        )


class DuplicateEntityException(AppException):
    def __init__(self, entity_name: str, field_name: str, value: Any):
        super().__init__(
            message=f"Ya existe un registro de {entity_name} con {field_name} '{value}'.",
            status_code=409,
            details={"entity": entity_name, "field": field_name, "value": str(value)},
        )


class BusinessRuleViolationException(AppException):
    def __init__(self, reason: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=reason,
            status_code=422,
            details=details,
        )
