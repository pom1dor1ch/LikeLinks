from pydantic import BaseModel


class PostCreate(BaseModel):
    post_url: str
    post_created_at: int  # Unix timestamp в миллисекундах
    is_priority: bool = False


class PostResponse(BaseModel):
    id: int
    post_url: str
    added_at: str
    post_created_at: int
    is_priority: bool
