import asyncio
import sys
from pathlib import Path

# Добавляем корень проекта в sys.path для корректных импортов
sys.path.insert(0, str(Path(__file__).parent))

from config.config_loader import load_config
from adspower.client import AdsPowerClient
from browser.browser_manager import BrowserManager
from parsing.like_interceptor import attach_to_browser
from utils.logger import setup_logger, log_info, log_error


async def run_with_profile(profile_name: str, config: dict) -> None:
    """
    Запускает браузер для указанного профиля AdsPower,
    навешивает перехватчик лайков и ждёт до остановки.
    """
    client = AdsPowerClient(local_port=config["local_port"])

    log_info(f"Поиск профиля '{profile_name}' в AdsPower...")
    profile = client.find_profile_by_name(profile_name)

    if profile is None:
        log_error(f"Профиль '{profile_name}' не найден. Операция отменена.")
        return

    log_info(f"Профиль найден: {profile.name} (id={profile.user_id})")

    async with BrowserManager(client, profile) as bm:
        browser = bm.browser
        log_info(f"Браузер готов. Contexts: {len(browser.contexts)}")

        await attach_to_browser(browser, config)
        log_info("Ожидание лайков... (Enter для остановки, Ctrl+C для выхода)")

        # Ждём до прерывания — input() в executor чтобы не блокировать event loop
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, input, "\nНажмите Enter для остановки профиля...\n")


async def main() -> None:
    setup_logger()
    config = load_config("config/config.json")

    log_info("=" * 50)
    log_info("LikeLinks Bot")
    log_info("=" * 50)

    while True:
        try:
            profile_name = input("\nВведите имя профиля AdsPower (или 'exit' для выхода): ").strip()
        except (EOFError, KeyboardInterrupt):
            log_info("Завершение работы.")
            break

        if profile_name.lower() in ("exit", "quit", "q"):
            log_info("Завершение работы.")
            break

        if not profile_name:
            log_error("Имя профиля не может быть пустым.")
            continue

        try:
            await run_with_profile(profile_name, config)
        except KeyboardInterrupt:
            log_info("Прервано пользователем.")
            break
        except Exception:
            from utils.logger import log_exception
            log_exception("main -- run_with_profile")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
