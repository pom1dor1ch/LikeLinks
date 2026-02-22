import aiosqlite
from datetime import datetime, timezone, timedelta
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
                post_created_at INTEGER NOT NULL,
                is_priority     INTEGER NOT NULL DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS subscribers (
                chat_id  INTEGER PRIMARY KEY,
                reports  INTEGER NOT NULL DEFAULT 0
            )
        """)
        await db.commit()

        # Миграция: добавляем is_priority если колонки ещё нет (старая БД)
        try:
            await db.execute("ALTER TABLE posts ADD COLUMN is_priority INTEGER NOT NULL DEFAULT 0")
            await db.commit()
        except Exception:
            pass  # колонка уже существует


# ─── Subscribers ────────────────────────────────────────────────────────────

async def is_authorized(chat_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        row = await (await db.execute(
            "SELECT 1 FROM subscribers WHERE chat_id = ?", (chat_id,)
        )).fetchone()
        return row is not None


async def add_subscriber(chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO subscribers (chat_id, reports) VALUES (?, 0)",
            (chat_id,),
        )
        await db.commit()


async def get_reports_enabled(chat_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        row = await (await db.execute(
            "SELECT reports FROM subscribers WHERE chat_id = ?", (chat_id,)
        )).fetchone()
        return bool(row[0]) if row else False


async def toggle_reports(chat_id: int) -> bool:
    """Переключает подписку на отчёты. Возвращает новое состояние."""
    async with aiosqlite.connect(DB_PATH) as db:
        row = await (await db.execute(
            "SELECT reports FROM subscribers WHERE chat_id = ?", (chat_id,)
        )).fetchone()
        if row is None:
            return False
        new_state = 0 if row[0] else 1
        await db.execute(
            "UPDATE subscribers SET reports = ? WHERE chat_id = ?",
            (new_state, chat_id),
        )
        await db.commit()
        return bool(new_state)


async def get_report_subscribers() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        rows = await (await db.execute(
            "SELECT chat_id FROM subscribers WHERE reports = 1"
        )).fetchall()
        return [row[0] for row in rows]


async def create_post(
    post_url: str,
    added_at: str,
    post_created_at: int,
    is_priority: bool,
) -> tuple[dict, str]:
    """
    Создаёт или обновляет запись поста.

    Returns tuple (post_dict, status) где status:
        "created"   — новая запись создана
        "updated"   — существующая запись повышена до приоритетной
        "duplicate" — дубликат, изменений нет
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            cursor = await db.execute(
                "INSERT INTO posts (post_url, added_at, post_created_at, is_priority) VALUES (?, ?, ?, ?)",
                (post_url, added_at, post_created_at, int(is_priority)),
            )
            await db.commit()
            row = await (await db.execute(
                "SELECT * FROM posts WHERE id = ?", (cursor.lastrowid,)
            )).fetchone()
            return dict(row), "created"

        except aiosqlite.IntegrityError:
            # Запись уже есть — повышаем приоритет только если новый запрос приоритетный
            if is_priority:
                await db.execute(
                    "UPDATE posts SET is_priority = 1 WHERE post_url = ? AND is_priority = 0",
                    (post_url,),
                )
                await db.commit()
                row = await (await db.execute(
                    "SELECT * FROM posts WHERE post_url = ?", (post_url,)
                )).fetchone()
                return dict(row), "updated"

            row = await (await db.execute(
                "SELECT * FROM posts WHERE post_url = ?", (post_url,)
            )).fetchone()
            return dict(row), "duplicate"


async def get_posts_sorted(limit: int = 50) -> list[dict]:
    """Возвращает посты, отсортированные по приоритету, затем по времени создания (новые первыми)."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await (await db.execute(
            "SELECT post_url, post_created_at, is_priority FROM posts "
            "ORDER BY is_priority DESC, post_created_at DESC LIMIT ?",
            (limit,),
        )).fetchall()
        return [dict(row) for row in rows]


async def get_all_posts() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await (await db.execute(
            "SELECT * FROM posts ORDER BY added_at DESC"
        )).fetchall()
        return [dict(row) for row in rows]


async def get_stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        total = (await (await db.execute(
            "SELECT COUNT(*) FROM posts"
        )).fetchone())[0]

        priority = (await (await db.execute(
            "SELECT COUNT(*) FROM posts WHERE is_priority = 1"
        )).fetchone())[0]

        cutoff_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        last_24h = (await (await db.execute(
            "SELECT COUNT(*) FROM posts WHERE added_at >= ?", (cutoff_24h,)
        )).fetchone())[0]

        return {"total": total, "priority": priority, "last_24h": last_24h}


async def cleanup_old_posts() -> int:
    """Удаляет записи старше 36 часов. Возвращает количество удалённых."""
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=36)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "DELETE FROM posts WHERE added_at < ?", (cutoff,)
        )
        await db.commit()
        return cursor.rowcount


async def clear_posts() -> int:
    """Удаляет все записи из таблицы posts. Возвращает количество удалённых."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("DELETE FROM posts")
        await db.commit()
        return cursor.rowcount
