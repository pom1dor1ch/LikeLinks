import asyncio
import sys
from datetime import datetime
from urllib.parse import urlparse
from pathlib import Path

import pytz
from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

sys.path.insert(0, str(Path(__file__).parent))

from config import load_config
from database.db import (
    init_db,
    get_stats,
    get_posts_sorted,
    is_authorized,
    add_subscriber,
    get_reports_enabled,
    toggle_reports,
    get_report_subscribers,
    clear_posts,
)

# chat_id → количество использованных попыток
_pending_auth: dict[int, int] = {}

# chat_id → ожидает ввода слова подтверждения очистки базы
_pending_clear: set[int] = set()


# ─── UI helpers ─────────────────────────────────────────────────────────────

def _format_stats(stats: dict) -> str:
    return (
        f"📊 <b>Статистика LikeLinks</b>\n\n"
        f"Всего ссылок в базе: <b>{stats['total']}</b>\n"
        f"Из них приоритетных: <b>{stats['priority']}</b>\n"
        f"Добавлено за 24ч: <b>{stats['last_24h']}</b>"
    )


async def _main_menu(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    stats = await get_stats()
    reports_on = await get_reports_enabled(chat_id)
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Обновить статистику", callback_data="stats")],
        [InlineKeyboardButton(
            text="🔕 Отписаться от отчётов" if reports_on else "📋 Получать отчёты",
            callback_data="toggle_reports",
        )],
        [InlineKeyboardButton(text="🔗 Список ссылок", callback_data="links")],
        [InlineKeyboardButton(text="🗑 Очистить базу", callback_data="clear_confirm")],
    ])
    return _format_stats(stats), keyboard


# ─── Handlers ───────────────────────────────────────────────────────────────

async def cmd_start(message: Message, password: str, max_attempts: int) -> None:
    chat_id = message.chat.id

    if await is_authorized(chat_id):
        text, keyboard = await _main_menu(chat_id)
        await message.answer(text, parse_mode="HTML", reply_markup=keyboard)
        return

    if chat_id in _pending_auth:
        await message.answer("🔐 Введите пароль для доступа:")
        return

    _pending_auth[chat_id] = 0
    await message.answer(f"🔐 Введите пароль для доступа (максимум {max_attempts} попыток):")


async def on_text(message: Message, password: str, max_attempts: int) -> None:
    chat_id = message.chat.id

    if chat_id in _pending_clear:
        if message.text == "Подтвердить":
            _pending_clear.discard(chat_id)
            deleted = await clear_posts()
            text, keyboard = await _main_menu(chat_id)
            await message.answer(
                f"✅ База очищена. Удалено записей: <b>{deleted}</b>",
                parse_mode="HTML",
            )
            await message.answer(text, parse_mode="HTML", reply_markup=keyboard)
        else:
            await message.answer(
                "Введите именно слово <b>Подтвердить</b> или нажмите ← Назад.",
                parse_mode="HTML",
            )
        return

    if chat_id not in _pending_auth:
        return

    if message.text == password:
        del _pending_auth[chat_id]
        await add_subscriber(chat_id)
        text, keyboard = await _main_menu(chat_id)
        await message.answer("✅ Доступ разрешён!")
        await message.answer(text, parse_mode="HTML", reply_markup=keyboard)
    else:
        _pending_auth[chat_id] += 1
        attempts_used = _pending_auth[chat_id]
        remaining = max_attempts - attempts_used

        if remaining <= 0:
            del _pending_auth[chat_id]
            await message.answer("🚫 Превышено максимальное количество попыток. Используйте /start чтобы попробовать снова.")
        else:
            await message.answer(f"❌ Неверный пароль. Осталось попыток: {remaining}")


async def on_stats(callback: CallbackQuery) -> None:
    chat_id = callback.message.chat.id
    if not await is_authorized(chat_id):
        await callback.answer("Нет доступа.")
        return

    text, keyboard = await _main_menu(chat_id)
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
    except TelegramBadRequest:
        pass  # сообщение не изменилось — ничего не делаем
    await callback.answer()


async def on_toggle_reports(callback: CallbackQuery) -> None:
    chat_id = callback.message.chat.id
    if not await is_authorized(chat_id):
        await callback.answer("Нет доступа.")
        return

    new_state = await toggle_reports(chat_id)
    text, keyboard = await _main_menu(chat_id)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
    await callback.answer(
        "✅ Вы подписались на отчёты" if new_state else "🔕 Вы отписались от отчётов"
    )


# ─── Clear database ─────────────────────────────────────────────────────────

async def on_clear_confirm(callback: CallbackQuery) -> None:
    chat_id = callback.message.chat.id
    if not await is_authorized(chat_id):
        await callback.answer("Нет доступа.")
        return

    _pending_clear.add(chat_id)
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← Назад", callback_data="main_menu")],
    ])
    await callback.message.edit_text(
        "⚠️ <b>Вы собираетесь удалить все ссылки из базы.</b>\n\n"
        "Напишите слово <b>Подтвердить</b> для подтверждения.",
        parse_mode="HTML",
        reply_markup=keyboard,
    )
    await callback.answer()


async def on_main_menu(callback: CallbackQuery) -> None:
    chat_id = callback.message.chat.id
    if not await is_authorized(chat_id):
        await callback.answer("Нет доступа.")
        return

    _pending_clear.discard(chat_id)
    text, keyboard = await _main_menu(chat_id)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
    await callback.answer()


# ─── Links list ─────────────────────────────────────────────────────────────

LINKS_PAGE_SIZE = 30


async def _build_links_page(
    page: int, tz: pytz.BaseTzInfo
) -> tuple[str, InlineKeyboardMarkup]:
    posts = await get_posts_sorted(limit=500)
    total = len(posts)

    if not posts:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="← Главное меню", callback_data="main_menu")],
        ])
        return "📭 База ссылок пуста.", keyboard

    total_pages = (total + LINKS_PAGE_SIZE - 1) // LINKS_PAGE_SIZE
    page = max(0, min(page, total_pages - 1))

    start = page * LINKS_PAGE_SIZE
    end = min(start + LINKS_PAGE_SIZE, total)

    lines = [f"🔗 <b>Ссылки</b> — стр. {page + 1}/{total_pages}, всего {total} шт.\n"]
    for p in posts[start:end]:
        dt = datetime.fromtimestamp(p["post_created_at"] / 1000, tz=tz)
        time_str = dt.strftime("%d.%m  %H:%M")
        star = "⭐ " if p["is_priority"] else ""
        url = p["post_url"]
        parsed = urlparse(url)
        short = parsed.path.lstrip("/")
        if parsed.query:
            short += "?" + parsed.query
        # Экранируем спецсимволы HTML в пути URL
        short = short.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        lines.append(f"{star}<a href=\"{url}\">{short}</a>  <i>({time_str})</i>")

    text = "\n".join(lines)

    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton(text="◀️ Пред.", callback_data=f"links_page_{page - 1}")
        )
    if page < total_pages - 1:
        nav_buttons.append(
            InlineKeyboardButton(text="След. ▶️", callback_data=f"links_page_{page + 1}")
        )

    rows = []
    if nav_buttons:
        rows.append(nav_buttons)
    rows.append([InlineKeyboardButton(text="← Главное меню", callback_data="main_menu")])

    return text, InlineKeyboardMarkup(inline_keyboard=rows)


async def on_links(callback: CallbackQuery, tz: pytz.BaseTzInfo) -> None:
    chat_id = callback.message.chat.id
    if not await is_authorized(chat_id):
        await callback.answer("Нет доступа.")
        return

    text, keyboard = await _build_links_page(0, tz)
    await callback.answer()
    try:
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=keyboard,
        )
    except TelegramBadRequest:
        await callback.message.answer(
            text,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=keyboard,
        )


async def on_links_page(callback: CallbackQuery, tz: pytz.BaseTzInfo) -> None:
    chat_id = callback.message.chat.id
    if not await is_authorized(chat_id):
        await callback.answer("Нет доступа.")
        return

    page = int(callback.data.split("_")[-1])
    text, keyboard = await _build_links_page(page, tz)
    await callback.answer()
    try:
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=keyboard,
        )
    except TelegramBadRequest:
        pass


# ─── Daily report ───────────────────────────────────────────────────────────

async def send_daily_report(bot: Bot) -> None:
    stats = await get_stats()
    text = (
        f"📅 <b>Вечерний отчёт</b>\n\n"
        f"Собрано за последние 24ч: <b>{stats['last_24h']}</b>\n"
        f"Всего в базе: <b>{stats['total']}</b>\n"
        f"Из них приоритетных: <b>{stats['priority']}</b>"
    )

    subscribers = await get_report_subscribers()
    for chat_id in subscribers:
        try:
            await bot.send_message(chat_id, text, parse_mode="HTML")
        except Exception as e:
            print(f"[Report] Не удалось отправить отчёт пользователю {chat_id}: {e}")


# ─── Entry point ────────────────────────────────────────────────────────────

async def main() -> None:
    await init_db()

    config = load_config()
    password = config["telegram_password"]
    max_attempts = int(config.get("max_password_attempts", 3))
    report_time = config.get("report_time", "20:00")
    tz = pytz.timezone(config.get("timezone", "Europe/Kiev"))

    bot = Bot(token=config["telegram_bot_token"])
    dp = Dispatcher()

    async def _start(msg: Message) -> None:
        await cmd_start(msg, password, max_attempts)

    async def _text(msg: Message) -> None:
        await on_text(msg, password, max_attempts)

    async def _links(cb: CallbackQuery) -> None:
        await on_links(cb, tz)

    async def _links_page(cb: CallbackQuery) -> None:
        await on_links_page(cb, tz)

    dp.message.register(_start, Command("start"))
    dp.message.register(_text, F.text, ~F.text.startswith("/"))
    dp.callback_query.register(on_stats, F.data == "stats")
    dp.callback_query.register(on_toggle_reports, F.data == "toggle_reports")
    dp.callback_query.register(_links, F.data == "links")
    dp.callback_query.register(_links_page, F.data.startswith("links_page_"))
    dp.callback_query.register(on_clear_confirm, F.data == "clear_confirm")
    dp.callback_query.register(on_main_menu, F.data == "main_menu")

    hour, minute = map(int, report_time.split(":"))
    scheduler = AsyncIOScheduler(timezone=tz)
    scheduler.add_job(send_daily_report, trigger="cron", hour=hour, minute=minute, args=[bot])
    scheduler.start()

    print(f"[Bot] Бот запущен. Отчёт в {report_time} ({config.get('timezone', 'Europe/Kiev')})")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
