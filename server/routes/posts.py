from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException

from auth import require_api_key
from database.db import create_post, get_all_posts
from models import PostCreate, PostResponse

router = APIRouter(prefix="/posts", tags=["posts"], dependencies=[Depends(require_api_key)])


@router.post("", response_model=PostResponse, status_code=201)
async def add_post(body: PostCreate):
    added_at = datetime.now(timezone.utc).isoformat()
    try:
        post = await create_post(
            post_url=body.post_url,
            added_at=added_at,
            post_created_at=body.post_created_at,
        )
    except Exception as e:
        if "UNIQUE constraint failed" in str(e):
            raise HTTPException(status_code=409, detail="Пост с таким URL уже существует")
        raise HTTPException(status_code=500, detail=str(e))
    return post


@router.get("", response_model=list[PostResponse])
async def list_posts():
    return await get_all_posts()
