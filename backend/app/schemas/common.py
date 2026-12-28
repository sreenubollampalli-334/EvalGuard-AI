"""Shared pagination and response schemas."""

from pydantic import BaseModel


class PaginatedResponse[T](BaseModel):
    """Deterministic paginated list envelope."""

    items: list[T]
    total: int
    page: int
    page_size: int


class MessageResponse(BaseModel):
    """Simple confirmation response."""

    message: str
