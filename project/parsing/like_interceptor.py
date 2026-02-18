from datetime import datetime, timezone
from typing import Callable, Awaitable, Optional

from playwright.async_api import Request, Browser

from parsing.api_client import add_post
from utils.logger import log_info, log_error, log_exception

FAVORITE_TWEET_URL = "https://x.com/i/api/graphql/lI07N6Otwv1PhnEgXILM7A/FavoriteTweet"
CREATE_RETWEET_URL = "https://x.com/i/api/graphql/LFho5rIi4xcKO90p9jwG7A/CreateRetweet"


def _create_handler(
    config: dict,
    target_url: str,
    is_priority: bool,
    on_post_added: Optional[Callable[[str, bool], Awaitable[None]]] = None,
):
    server_url = config["server_url"]
    api_key = config["server_api_key"]

    async def _on_request(request: Request) -> None:
        if request.url != target_url:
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
                log_error(f"[{'RETWEET' if is_priority else 'LIKE'}] Не найден cellInnerDiv для tweet_id={tweet_id}")
                return

            a_el = await cell.query_selector(f'a[href*="/status/{tweet_id}"]')
            href = await a_el.get_attribute("href")
            post_url = f"https://x.com{href}"

            time_el = await cell.query_selector("time[datetime]")
            if time_el is None:
                log_error(f"[{'RETWEET' if is_priority else 'LIKE'}] Не найден <time> для tweet_id={tweet_id}")
                return

            datetime_str = await time_el.get_attribute("datetime")
            dt = datetime.fromisoformat(datetime_str.replace("Z", "+00:00"))
            post_created_at_ms = int(dt.timestamp() * 1000)

            action = "RETWEET" if is_priority else "LIKE"
            log_info(f"[{action}] tweet_id={tweet_id} | url={post_url} | created_at={datetime_str}")

            result = await add_post(server_url, api_key, post_url, post_created_at_ms, is_priority)
            if result and on_post_added:
                await on_post_added(result, is_priority)

        except Exception:
            action = "RETWEET" if is_priority else "LIKE"
            log_exception(f"[{action}] _on_request")

    return _on_request


async def attach_to_browser(
    browser: Browser,
    config: dict,
    on_post_added: Optional[Callable[[str, bool], Awaitable[None]]] = None,
) -> None:
    """
    Навешивает перехватчики FavoriteTweet и CreateRetweet
    на все уже открытые страницы и на все страницы, которые откроются в будущем.
    """
    like_handler = _create_handler(config, FAVORITE_TWEET_URL, is_priority=False, on_post_added=on_post_added)
    retweet_handler = _create_handler(config, CREATE_RETWEET_URL, is_priority=True, on_post_added=on_post_added)

    def _attach_to_page(page) -> None:
        page.on("request", like_handler)
        page.on("request", retweet_handler)

    # Фильтрация по URL происходит внутри каждого handler'а,
    # поэтому оба вешаем на каждую страницу
    for context in browser.contexts:
        for page in context.pages:
            _attach_to_page(page)

        context.on("page", _attach_to_page)

    total_pages = sum(len(ctx.pages) for ctx in browser.contexts)
    log_info(f"Перехватчики (like + retweet) установлены на {total_pages} страниц(ах) в {len(browser.contexts)} контекст(ах)")
