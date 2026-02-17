import aiosqlite
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "posts.db"


async def init_db() -> None:
    DB_PATH.parent.mkdir(exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                post_url        TEXT    NOT NULL UNIQUE,
                added_at        TEXT    NOT NULL,
                post_created_at TEXT    NOT NULL
            )
        """)
        await db.commit()


async def create_post(post_url: str, added_at: str, post_created_at: str) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "INSERT INTO posts (post_url, added_at, post_created_at) VALUES (?, ?, ?)",
            (post_url, added_at, post_created_at),
        )
        await db.commit()
        row = await (await db.execute(
            "SELECT * FROM posts WHERE id = ?", (cursor.lastrowid,)
        )).fetchone()
        return dict(row)


async def get_all_posts() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await (await db.execute(
            "SELECT * FROM posts ORDER BY added_at DESC"
        )).fetchall()
        return [dict(row) for row in rows]
