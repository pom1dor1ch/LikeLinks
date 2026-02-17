import asyncio
from playwright.async_api import async_playwright, Browser
from adspower.client import AdsPowerClient, AdsPowerProfile
from utils.logger import log_info, log_error, log_exception


class BrowserManager:
    """
    Управляет жизненным циклом браузера AdsPower + Playwright.
    Использует async context manager для автоматической очистки.

    Пример использования:
        async with BrowserManager(client, profile) as bm:
            browser = bm.browser
            page = browser.contexts[0].pages[0]
    """

    def __init__(self, client: AdsPowerClient, profile: AdsPowerProfile):
        self.client = client
        self.profile = profile
        self.browser: Browser | None = None
        self._playwright = None

    async def __aenter__(self) -> "BrowserManager":
        await self.open(max_retries=3)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    async def open(self, max_retries: int = 3) -> None:
        """Запускает браузер AdsPower и подключается к нему через CDP."""
        pname = self.profile.name

        for attempt in range(max_retries):
            try:
                log_info(f"{pname} -- Запуск браузера (попытка {attempt + 1}/{max_retries})...")

                browser_data = self.client.start_browser(self.profile.user_id)
                if browser_data is None:
                    raise Exception("AdsPower вернул ошибку при запуске браузера")

                debug_port = browser_data["debug_port"]
                log_info(f"{pname} -- Браузер запущен, debug_port={debug_port}")
                log_info(f"{pname} -- Подключение через CDP...")

                self._playwright = await async_playwright().start()
                self.browser = await self._playwright.chromium.connect_over_cdp(
                    f"http://127.0.0.1:{debug_port}",
                    timeout=10000
                )

                log_info(f"{pname} -- ✓ Браузер подключён успешно")
                return

            except asyncio.CancelledError:
                log_info(f"{pname} -- Открытие браузера прервано")
                await self._force_close()
                raise

            except Exception as e:
                error_str = str(e)
                log_error(f"{pname} -- Ошибка при открытии (попытка {attempt + 1}/{max_retries}): {error_str}")
                await self._force_close()

                if attempt < max_retries - 1:
                    pause = 10 if "Timeout" in error_str else 5
                    log_info(f"{pname} -- Пауза {pause} сек перед повтором...")
                    await asyncio.sleep(pause)
                else:
                    log_exception(f"{pname} -- open")
                    raise

    async def close(self) -> None:
        """Закрывает браузер через AdsPower API и останавливает Playwright."""
        pname = self.profile.name

        if self.browser is not None:
            success = self.client.stop_browser(self.profile.user_id)
            if success:
                log_info(f"{pname} -- Браузер закрыт")
            self.browser = None

        if self._playwright is not None:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    async def _force_close(self) -> None:
        """Принудительно закрывает браузер без проброса ошибок. Используется при повторных попытках."""
        try:
            self.client.stop_browser(self.profile.user_id)
        except Exception:
            pass
        finally:
            self.browser = None
            if self._playwright is not None:
                try:
                    await self._playwright.stop()
                except Exception:
                    pass
                self._playwright = None
