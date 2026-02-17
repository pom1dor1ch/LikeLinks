from pydantic import BaseModel


class PostCreate(BaseModel):
    post_url: str
    post_created_at: str  # ISO 8601: "2024-01-15T12:30:00"


class PostResponse(BaseModel):
    id: int
    post_url: str
    added_at: str
    post_created_at: str
