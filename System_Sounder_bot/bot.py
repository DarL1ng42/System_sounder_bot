import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from aiohttp import web
import threading

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters
)

from config import BOT_TOKEN, ADMIN_CHAT_ID
from db import init_db, add_admin, remove_admin, get_all_admins

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# --- HTTP-сервер для приёма заявок (работает параллельно с polling) ---
async def handle_notify(request):
    try:
        data = await request.json()
        required = ['fio', 'phone', 'email', 'course']
        if not all(k in data for k in required):
            return web.json_response({"error": "Missing fields", "required": required}, status=400)

        # Отправляем уведомление через бота
        await send_notification_to_all(bot_app, data)
        return web.json_response({"status": "ok", "message": "Notification sent"})
    except json.JSONDecodeError:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    except Exception as e:
        logger.error(f"HTTP notify error: {e}")
        return web.json_response({"error": str(e)}, status=500)

async def start_http_server():
    app = web.Application()
    app.router.add_post('/notify', handle_notify)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, 'localhost', 8001)
    await site.start()
    logger.info("HTTP server started at http://localhost:8001/notify")

# --- Функция отправки уведомлений ---
async def send_notification_to_all(context_or_app, data: dict):
    # Внутри HTTP-обработчика у нас нет `context`, но есть `application.bot`
    if hasattr(context_or_app, 'bot'):
        bot = context_or_app.bot
    else:
        bot = context_or_app  # fallback

    admins = get_all_admins()
    if not admins:
        logger.warning("Нет администраторов для уведомления!")
        return

    message = (
        "*Новая заявка!*\n\n"
        f"*ФИО:* {data.get('fio', '—')}\n"
        f"*Телефон:* {data.get('phone', '—')}\n"
        f"*Email:* {data.get('email', '—')}\n"
        f"*Курс:* {data.get('course', '—')}"
    )

    for chat_id, _, _ in admins:
        try:
            await bot.send_message(chat_id=chat_id, text=message, parse_mode='Markdown')
        except Exception as e:
            logger.error(f"Не удалось отправить уведомление в {chat_id}: {e}")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    keyboard = [
        [InlineKeyboardButton("Список админов", callback_data="list_admins")],
        [InlineKeyboardButton("Добавить себя", callback_data="add_me")],
        [InlineKeyboardButton("Удалить себя", callback_data="remove_me")]
    ]
    if update.effective_user.id == ADMIN_CHAT_ID:
        keyboard.append([InlineKeyboardButton("Добавить по ID", callback_data="add_by_id")])

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"Привет, {user.first_name}!\nЭто бот уведомлений о заявках.\nВыберите действие:",
        reply_markup=reply_markup
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = update.effective_user

    if query.data == "list_admins":
        admins = get_all_admins()
        if not admins:
            text = "Список админов пуст."
        else:
            lines = []
            for chat_id, username, first_name in admins:
                name = f"{first_name or ''} (@{username})" if username else f"{first_name or '—'} (ID: {chat_id})"
                lines.append(f"• {name}")
            text = "Текущие получатели уведомлений:\n" + "\n".join(lines)
        await query.edit_message_text(text=text)

    elif query.data == "add_me":
        add_admin(user.id, user.username, user.first_name)
        await query.edit_message_text("Вы добавлены в список получателей!")

    elif query.data == "remove_me":
        remove_admin(user.id)
        await query.edit_message_text("Вы удалены из списка.")

    elif query.data == "add_by_id":
        if user.id != ADMIN_CHAT_ID:
            await query.edit_message_text("Запрещено.")
            return
        context.user_data['awaiting_chat_id'] = True
        await query.edit_message_text("Отправьте chat_id пользователя (целое число):")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get('awaiting_chat_id'):
        try:
            chat_id = int(update.message.text.strip())
            try:
                user_info = await context.bot.get_chat(chat_id)
                username = user_info.username
                first_name = user_info.first_name
            except Exception:
                username = None
                first_name = None
            add_admin(chat_id, username, first_name)
            name = f"{first_name or ''} (@{username})" if username else f"ID: {chat_id}"
            await update.message.reply_text(f"Пользователь {name} добавлен!")
        except ValueError:
            await update.message.reply_text("Некорректный chat_id. Отправьте целое число.")
        context.user_data['awaiting_chat_id'] = False

async def test_notify(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_CHAT_ID:
        await update.message.reply_text("Только админ может тестировать рассылку.")
        return

    test_data = {
        "fio": "Иванов Иван Иванович",
        "phone": "+7 (999) 123-45-67",
        "email": "ivan@example.com",
        "course": "Python-разработка"
    }
    await send_notification_to_all(context.application, test_data)
    await update.message.reply_text("Тестовое уведомление отправлено!")

# --- Глобальная переменная для доступа к application из HTTP-сервера ---
bot_app = None

def main():
    global bot_app
    init_db()

    # Автоматически добавляем главного админа (удобно для тестов)
    add_admin(ADMIN_CHAT_ID, "admin", "Главный Админ")

    application = ApplicationBuilder().token(BOT_TOKEN).build()
    bot_app = application  # сохраняем для HTTP-сервера

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("test_notify", test_notify))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Запускаем HTTP-сервер в отдельном потоке (асинхронно)
    def run_http_in_thread():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(start_http_server())
        loop.run_forever()

    threading.Thread(target=run_http_in_thread, daemon=True).start()

    logger.info("Бот запущен! HTTP-сервер на http://localhost:8001/notify")
    application.run_polling()

if __name__ == '__main__':
    main()