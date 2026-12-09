import asyncio
import logging
import os
import random
import string
from datetime import datetime
from aiogram import Bot, Dispatcher, F, types
from aiogram.types import Message, BusinessConnection, BusinessMessagesDeleted, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
import aiosqlite
import ast
import operator

BOT_TOKEN = os.getenv("8696649567:AAEFX1BnoftUo1LDEv2nNifjpIN6Q6nHK6I")
DB_NAME = "history.db"
MEDIA_DIR = "saved_media"

os.makedirs(MEDIA_DIR, exist_ok=True)
logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Глобальная переменная для остановки спама
spam_tasks = {}

# --- БАЗА ДАННЫХ ---
async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''CREATE TABLE IF NOT EXISTS messages (
                            message_id INTEGER, chat_id INTEGER, sender_name TEXT, 
                            content_type TEXT, text TEXT, file_path TEXT, date TEXT,
                            PRIMARY KEY (chat_id, message_id))''')
        await db.commit()

# --- НАСТРОЙКИ (Кнопки как у Whisp) ---
@dp.message(Command("start"), F.chat.type == "private")
async def cmd_start(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ Автоскачка", callback_data="settings_save")],
        [InlineKeyboardButton(text="🔔 Уведомления", callback_data="settings_notify")],
        [InlineKeyboardButton(text="🌐 Язык: Русский", callback_data="settings_lang")]
    ])
    await message.answer(
        "⚙️ **Настройки Whisp**\n\n"
        "Здесь ты можешь подстроить бота под себя.\n\n"
        "Введи `.help` в бизнес-чате, чтобы увидеть команды.",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

@dp.callback_query(F.data.startswith("settings_"))
async def process_settings(callback: types.CallbackQuery):
    await callback.answer("Настройка сохранена", show_alert=True)

# --- БИЗНЕС СОБЫТИЯ ---
@dp.business_connection()
async def on_connection(connection: BusinessConnection):
    print(f"✅ Бизнес подключен! Владелец: {connection.user.id}")

@dp.business_message()
async def on_new_message(message: Message):
    if message.text and message.text.startswith("."):
        return # Пропускаем команды, чтобы они не сохранялись в базу

    text_content = message.text or message.caption or ""
    content_type = "text"
    file_path = None
    msg_id = message.message_id
    chat_id = message.chat.id

    try:
        if message.photo:
            content_type = "photo"
            file_path = f"{MEDIA_DIR}/{chat_id}_{msg_id}.jpg"
            await bot.download(message.photo[-1].file_id, destination=file_path)
        elif message.video:
            content_type = "video"
            file_path = f"{MEDIA_DIR}/{chat_id}_{msg_id}.mp4"
            await bot.download(message.video.file_id, destination=file_path)
        elif message.document:
            content_type = "document"
            file_path = f"{MEDIA_DIR}/{chat_id}_{msg_id}_{message.document.file_name}"
            await bot.download(message.document.file_id, destination=file_path)
    except Exception as e:
        logging.error(f"Ошибка медиа: {e}")

    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT OR REPLACE INTO messages VALUES (?, ?, ?, ?, ?, ?, ?)",
            (msg_id, chat_id, message.from_user.full_name, content_type, text_content, file_path, datetime.now().isoformat()))
        await db.commit()

@dp.edited_business_message()
async def on_edited_message(message: Message):
    new_text = message.text or message.caption or ""
    msg_id = message.message_id
    chat_id = message.chat.id
    
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT text FROM messages WHERE message_id = ? AND chat_id = ?", (msg_id, chat_id)) as cursor:
            row = await cursor.fetchone()
            old_text = row[0] if row else "Не найдено"
        await db.execute("UPDATE messages SET text = ? WHERE message_id = ? AND chat_id = ?", (new_text, msg_id, chat_id))
        await db.commit()

    await bot.send_message(
        business_connection_id=message.business_connection_id, 
        chat_id=chat_id,
        text=f"✏️ Сообщение изменено\n\nБыло:\n> {old_text}\n\nСтало:\n> {new_text}",
        parse_mode="Markdown"
    )

@dp.deleted_business_messages()
async def on_deleted_message(event: BusinessMessagesDeleted):
    for msg_id in event.message_ids:
        async with aiosqlite.connect(DB_NAME) as db:
            async with db.execute("SELECT sender_name, content_type, text, file_path FROM messages WHERE message_id = ? AND chat_id = ?", (msg_id, event.chat.id)) as cursor:
                row = await cursor.fetchone()
                if row:
                    sender_name, content_type, text, file_path = row
                    notify = f"🗑 **Удалено!**\nОт: {sender_name}\n"
                    if text: notify += f"Текст:\n> {text}\n"
                    try:
                        await bot.send_message(business_connection_id=event.business_connection_id, chat_id=event.chat.id, text=notify, parse_mode="Markdown")
                        if file_path and os.path.exists(file_path):
                            if content_type == "photo":
                                await bot.send_photo(event.chat.id, photo=open(file_path, "rb"), caption="📸 Удаленное фото")
                            elif content_type == "video":
                                await bot.send_video(event.chat.id, video=open(file_path, "rb"), caption="🎥 Удаленное видео")
                            elif content_type == "document":
                                await bot.send_document(event.chat.id, document=open(file_path, "rb"), caption="📄 Удаленный файл")
                    except Exception:
                        pass

# --- КОМАНДЫ (Точка) ---
@dp.business_message(F.text.startswith("."))
async def handle_dot_commands(message: Message):
    cmd = message.text[1:].lower().split()
    command = cmd[0]
    
    if command == "help":
        help_text = (
            "📋 **Список команд:**\n"
            ".help — Список команд\n"
            ".secret — Скрытая анимация\n"
            ".type — Печатать текст\n"
            ".calc — Калькулятор\n"
            ".password — Пароль\n"
            ".love — Сердечко\n"
            ".fuck — Анимация с матом\n"
            ".podkat — Русский подкат\n"
            ".copytg — Скопировать профиль (ответом)\n"
            ".spam — Спам (ответом на текст)\n"
            ".stop — Остановить спам"
        )
        await message.reply(help_text)

    elif command == "love":
        # Анимация сердечка (ID стандартного стикера с сердечком)
        await message.reply("❤️")
        await message.reply_dice(emoji="❤️") 

    elif command == "fuck":
        await message.reply("🤬 Пошёл нахуй!")
        await message.reply_dice(emoji="🎲") # Заглушка, так как нужна конкретная анимация

    elif command == "podkat":
        podkats = [
            "Ты случайно не устал? Потому что ты бегаешь в моих мыслях весь день.",
            "У тебя есть карта? Я потерялся в твоих глазах.",
            "Ты не подскажешь, как пройти к твоему сердцу?",
            "Если бы я был котом, я бы мяукал под твоим окном.",
            "Ты случайно не магнит? Потому что меня к тебе тянет."
        ]
        await message.reply(random.choice(podkats))

    elif command == "secret":
        msg = await message.reply("😶")
        await asyncio.sleep(1)
        await msg.edit_text("Ты")
        await asyncio.sleep(1)
        await msg.edit_text("Ты узнал")
        await asyncio.sleep(1)
        await msg.edit_text("Секрет...")

    elif command == "type":
        msg = await message.reply("П")
        for text in ["Пе", "Печ", "Печа", "Печатаю..."]:
            await asyncio.sleep(0.5)
            await msg.edit_text(text)

    elif command == "calc" and len(cmd) > 1:
        try:
            expr = " ".join(cmd[1:])
            allowed = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
            tree = ast.parse(expr, mode='eval')
            for node in ast.walk(tree):
                if isinstance(node, ast.BinOp) and type(node.op) not in allowed:
                    raise ValueError
            result = eval(compile(tree, '<string>', 'eval'))
            await message.reply(f"🧮 {expr} = {result}")
        except:
            await message.reply("Ошибка в примере")

    elif command == "password":
        length = 16
        if len(cmd) > 1 and cmd[1].isdigit(): length = int(cmd[1])
        pwd = ''.join(random.choices(string.ascii_letters + string.digits + "!@#$%^&*", k=length))
        await message.reply(f"🔐 `{pwd}`", parse_mode="Markdown")

    elif command == "copytg" and message.reply_to_message:
        user = message.reply_to_message.from_user
        try:
            photos = await bot.get_user_profile_photos(user.id, limit=1)
            if photos.total_count > 0:
                await message.reply("Копирую фото профиля...")
                await bot.send_photo(message.chat.id, photo=photos.photos[0][-1].file_id, caption=f"Профиль: {user.full_name}")
            else:
                await message.reply(f"У пользователя {user.full_name} нет фото профиля.")
        except Exception as e:
            await message.reply(f"Ошибка: {e}")

    elif command == "spam" and message.reply_to_message:
        text_to_spam = message.reply_to_message.text
        if not text_to_spam:
            await message.reply("Ответьте на текстовое сообщение.")
            return
        
        chat_id = message.chat.id
        await message.reply("🚀 Спам запущен! Введите .stop чтобы остановить.")
        
        async def spam_worker():
            while True:
                try:
                    await bot.send_message(chat_id, text_to_spam)
                    await asyncio.sleep(1.5) # Задержка между сообщениями
                except:
                    break
        
        spam_tasks[chat_id] = asyncio.create_task(spam_worker())

    elif command == "stop":
        chat_id = message.chat.id
        if chat_id in spam_tasks:
            spam_tasks[chat_id].cancel()
            del spam_tasks[chat_id]
            await message.reply("🛑 Спам остановлен.")
        else:
            await message.reply("Спам и так не запущен.")

# --- ЗАПУСК ---
async def main():
    await init_db()
    print("Бот запущен с расширенными командами!")
    await dp.start_polling(bot, allowed_updates=["message", "business_connection", "business_message", "edited_business_message", "deleted_business_messages"])

if __name__ == "__main__":
    asyncio.run(main())
