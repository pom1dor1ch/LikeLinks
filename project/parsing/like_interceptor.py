from playwright.async_api import Request, Browser
from utils.logger import log_info, log_error

FAVORITE_TWEET_URL = "https://x.com/i/api/graphql/lI07N6Otwv1PhnEgXILM7A/FavoriteTweet"


def _on_request(request: Request) -> None:
    if request.url != FAVORITE_TWEET_URL:
        return

    try:
        body = request.post_data_json()
        tweet_id = body["variables"]["tweet_id"]
        log_info(f"[LIKE] tweet_id={tweet_id}")
    except Exception as e:
        log_error(f"Ошибка при обработке FavoriteTweet запроса: {e}")


async def attach_to_browser(browser: Browser) -> None:
    """
    Навешивает перехватчик FavoriteTweet на все уже открытые страницы
    и на все страницы, которые откроются в будущем.
    """
    def _on_new_page(page) -> None:
        page.on("request", _on_request)

    for context in browser.contexts:
        for page in context.pages:
            page.on("request", _on_request)

        context.on("page", _on_new_page)

    total_pages = sum(len(ctx.pages) for ctx in browser.contexts)
    log_info(f"Перехватчик установлен на {total_pages} страниц(ах) в {len(browser.contexts)} контекст(ах)")
