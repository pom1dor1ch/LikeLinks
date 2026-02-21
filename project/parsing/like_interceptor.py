from datetime import datetime
from collections import OrderedDict
from typing import Callable, Awaitable, Optional

from playwright.async_api import Request, Response, Browser

from parsing.api_client import add_post
from utils.logger import log_info, log_warning, log_exception

FAVORITE_TWEET_URL = "https://x.com/i/api/graphql/lI07N6Otwv1PhnEgXILM7A/FavoriteTweet"
CREATE_RETWEET_URL = "https://x.com/i/api/graphql/LFho5rIi4xcKO90p9jwG7A/CreateRetweet"

CACHE_MAX = 150

# Callback: (status, post_url, created_at_ms, is_priority) -> None
PostCallback = Callable[[str, str, int, bool], Awaitable[None]]


# ─── Tweet cache ───────────────────────────────────────────────────────────────

class TweetCache:
    """LRU cache: tweet_id → (url, created_at_ms). Holds at most CACHE_MAX entries."""

    def __init__(self, max_size: int = CACHE_MAX):
        self._data: OrderedDict[str, tuple[str, int]] = OrderedDict()
        self._max = max_size

    def add(self, tweet_id: str, url: str, created_at_ms: int) -> None:
        if tweet_id in self._data:
            self._data.move_to_end(tweet_id)
            return
        if len(self._data) >= self._max:
            self._data.popitem(last=False)   # evict oldest
        self._data[tweet_id] = (url, created_at_ms)

    def get(self, tweet_id: str) -> tuple[str, int] | None:
        return self._data.get(tweet_id)

    def __len__(self) -> int:
        return len(self._data)


# ─── Timeline parsing ──────────────────────────────────────────────────────────

def _parse_created_at_ms(created_at: str) -> int:
    """'Fri Feb 20 15:09:30 +0000 2026' → Unix milliseconds (UTC)."""
    dt = datetime.strptime(created_at, "%a %b %d %H:%M:%S %z %Y")
    return int(dt.timestamp() * 1000)


def _collect_entries(obj: object, out: list) -> None:
    """Recursively find every 'entries' array in the JSON tree."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "entries" and isinstance(value, list):
                out.extend(value)
            else:
                _collect_entries(value, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_entries(item, out)


def _parse_tweet_entry(entry: dict) -> tuple[str, str, int] | None:
    """
    Parse one Timeline entry.
    Returns (tweet_id, url, created_at_ms) or None if not a regular tweet entry.
    """
    try:
        content = entry.get("content", {})
        if content.get("__typename") != "TimelineTimelineItem":
            return None

        item_content = content.get("itemContent", {})
        if item_content.get("__typename") != "TimelineTweet":
            return None

        result = item_content["tweet_results"]["result"]

        # Promoted / visibility-restricted tweets are wrapped one level deeper
        if result.get("__typename") == "TweetWithVisibilityResults":
            result = result.get("tweet", result)

        # Skip tombstones and other non-tweet types
        if result.get("__typename") not in ("Tweet", None):
            return None

        tweet_id = result.get("rest_id") or result.get("legacy", {}).get("id_str")
        legacy = result.get("legacy", {})
        created_at_str = legacy.get("created_at")

        if not tweet_id or not created_at_str:
            return None

        created_at_ms = _parse_created_at_ms(created_at_str)

        user_result = result.get("core", {}).get("user_results", {}).get("result", {})
        screen_name = (
            user_result.get("core", {}).get("screen_name")
            or user_result.get("legacy", {}).get("screen_name")
        )
        if not screen_name:
            return None

        url = f"https://x.com/{screen_name}/status/{tweet_id}"
        return tweet_id, url, created_at_ms

    except Exception:
        return None


# ─── Handlers ──────────────────────────────────────────────────────────────────

def _make_timeline_handler(cache: TweetCache):
    """Response handler: intercepts all Timeline API calls and populates the cache."""

    async def _on_response(response: Response) -> None:
        if "Timeline" not in response.url:
            return
        try:
            data = await response.json()
        except Exception:
            return

        entries: list = []
        _collect_entries(data, entries)

        added = 0
        for entry in entries:
            parsed = _parse_tweet_entry(entry)
            if parsed:
                tweet_id, url, created_at_ms = parsed
                cache.add(tweet_id, url, created_at_ms)
                added += 1

        if added:
            log_info(f"[CACHE] +{added} постов из Timeline (всего в кэше: {len(cache)})")

    return _on_response


def _make_action_handler(
    config: dict,
    target_url: str,
    is_priority: bool,
    cache: TweetCache,
    on_post_added: Optional[PostCallback],
):
    """Request handler for FavoriteTweet / CreateRetweet — looks up data from cache."""

    server_url = config["server_url"]
    api_key = config["server_api_key"]
    action = "RETWEET" if is_priority else "LIKE"

    async def _on_request(request: Request) -> None:
        if request.url != target_url:
            return
        try:
            body = request.post_data_json
            tweet_id = body["variables"]["tweet_id"]

            cached = cache.get(tweet_id)
            if cached is None:
                log_warning(f"[{action}] tweet_id={tweet_id} не найден в кэше — прокрутите ленту")
                return

            post_url, created_at_ms = cached
            log_info(f"[{action}] tweet_id={tweet_id} | url={post_url}")

            result = await add_post(server_url, api_key, post_url, created_at_ms, is_priority)
            if result and on_post_added:
                await on_post_added(result, post_url, created_at_ms, is_priority)

        except Exception:
            log_exception(f"[{action}] _on_request")

    return _on_request


# ─── Entry point ───────────────────────────────────────────────────────────────

async def attach_to_browser(
    browser: Browser,
    config: dict,
    on_post_added: Optional[PostCallback] = None,
) -> None:
    """
    Sets up two interception layers on every page (current and future):
      1. Response interceptor — any *Timeline* URL → populate TweetCache
      2. Request interceptor — FavoriteTweet / CreateRetweet → look up cache → send to server
    """
    cache = TweetCache()

    timeline_handler = _make_timeline_handler(cache)
    like_handler     = _make_action_handler(config, FAVORITE_TWEET_URL, False, cache, on_post_added)
    retweet_handler  = _make_action_handler(config, CREATE_RETWEET_URL, True,  cache, on_post_added)

    def _attach_to_page(page) -> None:
        page.on("response", timeline_handler)
        page.on("request",  like_handler)
        page.on("request",  retweet_handler)

    for context in browser.contexts:
        for page in context.pages:
            _attach_to_page(page)
        context.on("page", _attach_to_page)

    total_pages = sum(len(ctx.pages) for ctx in browser.contexts)
    log_info(f"Перехватчики установлены на {total_pages} стр. в {len(browser.contexts)} контекст(ах)")
