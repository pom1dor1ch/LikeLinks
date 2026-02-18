from datetime import datetime, timezone

from playwright.async_api import Request, Browser

from parsing.api_client import add_post
from utils.logger import log_info, log_error, log_exception

FAVORITE_TWEET_URL = "https://x.com/i/api/graphql/lI07N6Otwv1PhnEgXILM7A/FavoriteTweet"


def _create_handler(config: dict):
    server_url = config["server_url"]
    api_key = config["server_api_key"]

    async def _on_request(request: Request) -> None:
        if request.url != FAVORITE_TWEET_URL:
            return

        try:
            body = request.post_data_json
            tweet_id = body["variables"]["tweet_id"]

            page = request.frame.page

            # Ищем cellInnerDiv, содержащий ссылку на нужный твит
            cell = await page.query_selector(
                f'div[data-testid="cellInnerDiv"]:has(a[href*="/status/{tweet_id}"])'
            )
            if cell is None:
                log_error(f"[LIKE] Не найден cellInnerDiv для tweet_id={tweet_id}")
                return

            a_el = await cell.query_selector(f'a[href*="/status/{tweet_id}"]')
            href = await a_el.get_attribute("href")
            post_url = f"https://x.com{href}"

            time_el = await cell.query_selector("time[datetime]")
            if time_el is None:
                log_error(f"[LIKE] Не найден <time> для tweet_id={tweet_id}")
                return

            datetime_str = await time_el.get_attribute("datetime")
            dt = datetime.fromisoformat(datetime_str.replace("Z", "+00:00"))
            post_created_at_ms = int(dt.timestamp() * 1000)

            log_info(f"[LIKE] tweet_id={tweet_id} | url={post_url} | created_at={datetime_str}")

            await add_post(server_url, api_key, post_url, post_created_at_ms)

        except Exception:
            log_exception("[LIKE] _on_request")

    return _on_request


async def attach_to_browser(browser: Browser, config: dict) -> None:
    """
    Навешивает перехватчик FavoriteTweet на все уже открытые страницы
    и на все страницы, которые откроются в будущем.
    """
    handler = _create_handler(config)

    def _on_new_page(page) -> None:
        page.on("request", handler)

    for context in browser.contexts:
        for page in context.pages:
            page.on("request", handler)

        context.on("page", _on_new_page)

    total_pages = sum(len(ctx.pages) for ctx in browser.contexts)
    log_info(f"Перехватчик установлен на {total_pages} страниц(ах) в {len(browser.contexts)} контекст(ах)")
