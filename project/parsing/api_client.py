import httpx
from utils.logger import log_info, log_warning, log_error


async def add_post(server_url: str, api_key: str, post_url: str, post_created_at: int) -> bool:
    """
    Отправляет запрос на добавление поста в базу данных сервера.
    Возвращает True если запись создана, False если уже существует или ошибка.
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{server_url}/api/posts",
                json={"post_url": post_url, "post_created_at": post_created_at},
                headers={"X-API-Key": api_key},
                timeout=10,
            )

        if response.status_code == 201:
            log_info(f"[API] Пост добавлен: {post_url}")
            return True
        elif response.status_code == 409:
            log_warning(f"[API] Пост уже в базе: {post_url}")
            return False
        else:
            log_error(f"[API] Ошибка {response.status_code}: {response.text}")
            return False

    except Exception as e:
        log_error(f"[API] Не удалось отправить пост: {e}")
        return False
