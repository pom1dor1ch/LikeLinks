import httpx
from utils.logger import log_info, log_warning, log_error, log_exception


async def add_post(
    server_url: str,
    api_key: str,
    post_url: str,
    post_created_at: int,
    is_priority: bool = False,
) -> str | None:
    """
    Отправляет запрос на добавление поста в базу данных сервера.

    Returns:
        "created" — новая запись создана
        "updated" — существующая запись повышена до приоритетной
        None      — дубликат или ошибка
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{server_url}/api/posts",
                json={
                    "post_url": post_url,
                    "post_created_at": post_created_at,
                    "is_priority": is_priority,
                },
                headers={"X-API-Key": api_key},
                timeout=30,
            )

        if response.status_code == 201:
            log_info(f"[API] Добавлен: {post_url}")
            return "created"
        elif response.status_code == 200:
            log_info(f"[API] Повышен до приоритетного: {post_url}")
            return "updated"
        elif response.status_code == 409:
            log_warning(f"[API] Уже в базе: {post_url}")
            return None
        else:
            log_error(f"[API] Ошибка {response.status_code}: {response.text}")
            return None

    except Exception:
        log_exception("[API] add_post")
        return None
