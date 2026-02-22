import asyncio
import sys
from pathlib import Path
from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

sys.path.insert(0, str(Path(__file__).parent))

from auth import require_api_key
from config import load_config
from database.db import init_db, cleanup_old_posts, get_report_subscribers
from routes.posts import router as posts_router


async def _cleanup_loop() -> None:
    while True:
        await asyncio.sleep(3600)  # раз в час
        deleted = await cleanup_old_posts()
        if deleted > 0:
            print(f"[Cleanup] Удалено {deleted} устаревших записей (>36ч)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    cleanup_task = asyncio.create_task(_cleanup_loop())
    yield
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="LikeLinks API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(posts_router, prefix="/api")


@app.get("/api")
async def root():
    return {"name": "LikeLinks API", "version": "1.0.0"}


@app.get("/api/subscribers", dependencies=[Depends(require_api_key)])
async def list_subscribers() -> list[int]:
    return await get_report_subscribers()


if __name__ == "__main__":
    config = load_config()
    uvicorn.run("main:app", host="0.0.0.0", port=config["port"], reload=False)
