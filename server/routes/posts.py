from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response

from auth import require_api_key
from database.db import create_post, get_all_posts, get_stats, clear_posts
from models import PostCreate, PostResponse

router = APIRouter(prefix="/posts", tags=["posts"], dependencies=[Depends(require_api_key)])


@router.post("", response_model=PostResponse)
async def add_post(body: PostCreate, response: Response):
    added_at = datetime.now(timezone.utc).isoformat()
    try:
        post, status = await create_post(
            post_url=body.post_url,
            added_at=added_at,
            post_created_at=body.post_created_at,
            is_priority=body.is_priority,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    if status == "created":
        response.status_code = 201
    elif status == "updated":
        response.status_code = 200
    else:  # duplicate
        raise HTTPException(status_code=409, detail="Пост с таким URL уже существует")

    return post


@router.get("/stats")
async def stats():
    return await get_stats()


@router.get("", response_model=list[PostResponse])
async def list_posts():
    return await get_all_posts()


@router.delete("")
async def clear_all_posts():
    deleted = await clear_posts()
    return {"deleted": deleted}
