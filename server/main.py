import sys
from pathlib import Path
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

sys.path.insert(0, str(Path(__file__).parent))

from config import load_config
from database.db import init_db
from routes.posts import router as posts_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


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


if __name__ == "__main__":
    config = load_config()
    uvicorn.run("main:app", host="0.0.0.0", port=config["port"], reload=False)
