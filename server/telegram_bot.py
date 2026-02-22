import asyncio
import sys
from datetime import datetime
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

async def on_links(callback: CallbackQuery, tz: pytz.BaseTzInfo) -> None:
    chat_id = callback.message.chat.id
    if not await is_authorized(chat_id):
        await callback.answer("Нет доступа.")
        return

    posts = await get_posts_sorted(limit=50)
    await callback.answer()

    if not posts:
        await callback.message.answer("📭 База ссылок пуста.")
        return

    lines = [f"🔗 <b>Ссылки</b> — {len(posts)} шт. (⭐ приоритет, затем новые)\n"]
    for p in posts:
        dt = datetime.fromtimestamp(p["post_created_at"] / 1000, tz=tz)
        time_str = dt.strftime("%d.%m  %H:%M")
        star = "⭐ " if p["is_priority"] else ""
        lines.append(f"{star}{p['post_url']}  <i>({time_str})</i>")

    # Telegram limit is 4096 chars; split into chunks if needed
    text = "\n".join(lines)
    chunk_size = 4000
    for i in range(0, len(text), chunk_size):
        await callback.message.answer(
            text[i : i + chunk_size],
            parse_mode="HTML",
            disable_web_page_preview=True,
        )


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

    dp.message.register(_start, Command("start"))
    dp.message.register(_text, F.text, ~F.text.startswith("/"))
    dp.callback_query.register(on_stats, F.data == "stats")
    dp.callback_query.register(on_toggle_reports, F.data == "toggle_reports")
    dp.callback_query.register(_links, F.data == "links")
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
