from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CallbackQuery
)
import asyncio
import logging
import os
import sqlite3
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton
)
from dotenv import load_dotenv


# Завантаження токена
load_dotenv(Path(__file__).resolve().parent / ".env", override=True)
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 1046595730
print("ADMIN_ID:", ADMIN_ID)
if not TOKEN:
    raise ValueError("Токен не знайдено!")

# Створення бота
bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())


# Підключення бази даних
def init_db():
    conn = sqlite3.connect("teplo.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            problem TEXT,
            address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'Нова'
        )
    """)

    cursor.execute("PRAGMA table_info(applications)")
    columns = [column[1] for column in cursor.fetchall()]

    if "status" not in columns:
        cursor.execute("""
            ALTER TABLE applications
            ADD COLUMN status TEXT DEFAULT 'Нова'
        """)

    conn.commit()
    conn.close()


# Стани створення заявки
class ApplicationStates(StatesGroup):
    problem = State()
    address = State()


# Головне меню
cancel_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="❌ Скасувати")]
    ],
    resize_keyboard=True
)
main_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="🔧 Залишити заявку"),
            KeyboardButton(text="📋 Мої заявки")
        ],
        [
            KeyboardButton(text="ℹ️ Інформація"),
            KeyboardButton(text="📞 Контакти")
        ],
        [
            KeyboardButton(text="❓ Часті запитання")
        ]
    ],
    resize_keyboard=True
)


# Команда старт
@dp.message(CommandStart())
async def start_command(message: Message, state: FSMContext):
    await state.clear()

    await message.answer(
        "Вітаємо у TeploHelpBot!\n\n"
        "Я — інформаційний бот підприємства.\n"
        "Оберіть потрібний розділ у меню:",
        reply_markup=main_keyboard
    )


# Початок створення заявки
@dp.message(F.text == "🔧 Залишити заявку")
async def application(message: Message, state: FSMContext):
    await state.set_state(ApplicationStates.problem)

    await message.answer(
        "Для створення заявки опишіть вашу проблему.\n\n"
        "Наприклад: відсутнє опалення у квартирі.",
        reply_markup=cancel_keyboard
    )


# Скасування заявки
@dp.message(F.text == "❌ Скасувати")
@dp.message(Command("cancel"))
async def cancel_application(message: Message, state: FSMContext):
    await state.clear()

    await message.answer(
        "❌ Створення заявки скасовано.",
        reply_markup=main_keyboard
    )

# Отримання опису проблеми
@dp.message(ApplicationStates.problem)
async def get_problem(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Будь ласка, введіть текст проблеми.")
        return

    await state.update_data(problem=message.text)
    await state.set_state(ApplicationStates.address)

    await message.answer(
        "Дякую! Тепер введіть адресу, за якою виникла проблема."
    )


# Отримання адреси та збереження заявки
@dp.message(ApplicationStates.address)
async def get_address(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Будь ласка, введіть адресу текстом.")
        return

    data = await state.get_data()
    problem = data["problem"]
    address = message.text

    conn = sqlite3.connect("teplo.db")
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO applications (user_id, problem, address) VALUES (?, ?, ?)",
        (message.from_user.id, problem, address)
    )

    application_id = cursor.lastrowid

    conn.commit()
    conn.close()

    await state.clear()

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔵 В обробці",
                    callback_data=f"status_{application_id}_process"
                ),
                InlineKeyboardButton(
                    text="🟢 Виконана",
                    callback_data=f"status_{application_id}_done"
                )
            ]
        ]
    )

    try:
        await bot.send_message(
            ADMIN_ID,
            f"🔔 НОВА ЗАЯВКА!\n\n"
            f"Заявка №{application_id}\n"
            f"Проблема: {problem}\n"
            f"Адреса: {address}\n"
            f"Статус: Нова",
            reply_markup=keyboard
        )
    except Exception as e:
        logging.warning(f"Помилка сповіщення: {e}")

    await message.answer(
        f"✅ Вашу заявку успішно створено!\n\n"
        f"Номер заявки: №{application_id}\n"
        f"Проблема: {problem}\n"
        f"Адреса: {address}\n\n"
        "Дякуємо за звернення!",
        reply_markup=main_keyboard
    )


# Інформація
# Перегляд власних заявок
@dp.message(F.text == "📋 Мої заявки")
async def my_applications(message: Message):
    conn = sqlite3.connect("teplo.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, problem, address, created_at, status
        FROM applications
        WHERE user_id = ?
        ORDER BY id DESC
    """, (message.from_user.id,))

    applications = cursor.fetchall()
    conn.close()

    if not applications:
        await message.answer("У вас поки немає заявок.")
        return

    icons = {
        "Нова": "🟡",
        "В обробці": "🔵",
        "Виконана": "🟢"
    }

    await message.answer("📋 ВАШІ ЗАЯВКИ")

    for app in applications:
        icon = icons.get(app[4], "⚪")

        await message.answer(
            f"Заявка №{app[0]}\n"
            f"Проблема: {app[1]}\n"
            f"Адреса: {app[2]}\n"
            f"Дата: {app[3]}\n"
            f"Статус: {icon} {app[4]}"
        )


# Контакти
@dp.message(F.text == "📞 Контакти")
async def contacts(message: Message):
    await message.answer(
        "📞 КОНТАКТИ ПІДПРИЄМСТВА\n\n"
        "📍 Адреса:\n"
        "м. Івано-Франківськ,\n"
        "вул. Богдана Хмельницького, 59А\n\n"
        "🚨 Аварійно-диспетчерська служба:\n"
        "15-82\n"
        "+380342564782\n"
        "+380671101173\n\n"
        "💳 Довідка щодо заборгованості:\n"
        "+380342506200\n\n"
        "📧 Email: office@tke.if.ua\n\n"
        "🕒 Графік роботи:\n"
        "Пн-Чт: 08:00-17:15\n"
        "Пт: 08:00-16:00\n"
        "Обід: 12:00-13:00\n\n"
        "🌐 https://tke.if.ua/"
    )


# Часті запитання
@dp.message(F.text == "❓ Часті запитання")
async def questions(message: Message):
    await message.answer(
        "❓ ЧАСТІ ЗАПИТАННЯ\n\n"
        "1. Що робити, якщо немає опалення?\n"
        "Зверніться до диспетчерської служби.\n\n"
        "2. Як перевірити статус заявки в боті?\n"
        "Перейдіть у розділ «Мої заявки».\n\n"
        "3. Як дізнатися заборгованість?\n"
        "Зателефонуйте за номером +380342506200.\n\n"
        "4. Де переглянути актуальні тарифи?\n"
        "На офіційному сайті https://tke.if.ua/\n\n"
        "5. Що робити в аварійній ситуації?\n"
        "Зателефонуйте за номером 15-82.\n\n"
        "⚠️ Бот є навчальним прототипом. "
        "Заявки не передаються офіційним службам."
    )


# Адмін-панель
@dp.message(Command("admin"))

async def admin_panel(message: Message, state: FSMContext):
    print("ID користувача:", message.from_user.id)
    print("ID адміністратора:", ADMIN_ID)
    print("ID збігаються:", message.from_user.id == ADMIN_ID)

    if message.from_user.id != ADMIN_ID:
        await message.answer("⛔ Доступ заборонено!")
        return

    await state.clear()

    conn = sqlite3.connect("teplo.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, problem, address, status
        FROM applications
        ORDER BY id DESC
    """)

    applications = cursor.fetchall()
    conn.close()

    if not applications:
        await message.answer("Заявок поки немає.")
        return

    await message.answer("⚙️ АДМІН-ПАНЕЛЬ")

    for app in applications:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔵 В обробці",
                        callback_data=f"status_{app[0]}_process"
                    ),
                    InlineKeyboardButton(
                        text="🟢 Виконана",
                        callback_data=f"status_{app[0]}_done"
                    )
                ]
            ]
        )

        await message.answer(
            f"Заявка №{app[0]}\n"
            f"Проблема: {app[1]}\n"
            f"Адреса: {app[2]}\n"
            f"Статус: {app[3]}",
            reply_markup=keyboard
        )
        # Зміна статусу заявки
# Зміна статусу заявки
@dp.callback_query(F.data.startswith("status_"))
async def change_status(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer(
            "Доступ заборонено!",
            show_alert=True
        )
        return

    _, app_id, action = callback.data.split("_")

    statuses = {
        "process": "В обробці",
        "done": "Виконана"
    }

    if action not in statuses:
        await callback.answer("Невідомий статус")
        return

    status = statuses[action]

    conn = sqlite3.connect("teplo.db")
    cursor = conn.cursor()

    cursor.execute(
        "SELECT user_id, status FROM applications WHERE id = ?",
        (app_id,)
    )

    application = cursor.fetchone()

    if not application:
        conn.close()
        await callback.answer("Заявку не знайдено!")
        return

    user_id, old_status = application

    if old_status == status:
        conn.close()
        await callback.answer("Цей статус вже встановлено!")
        return

    cursor.execute(
        "UPDATE applications SET status = ? WHERE id = ?",
        (status, app_id)
    )

    conn.commit()
    conn.close()

    await callback.answer("Статус оновлено!")

    await callback.message.edit_text(
        callback.message.text.rsplit("\nСтатус:", 1)[0]
        + f"\nСтатус: {status}",
        reply_markup=callback.message.reply_markup
    )

    try:
        await bot.send_message(
            user_id,
            f"🔔 ОНОВЛЕННЯ ЗАЯВКИ\n\n"
            f"Номер заявки: №{app_id}\n"
            f"Новий статус: {status}\n\n"
            "Дякуємо за звернення!"
        )
    except Exception as e:
        logging.warning(f"Помилка сповіщення: {e}")

# Запуск бота

# Інформація про підприємство
@dp.message(F.text == "ℹ️ Інформація")
async def information(message: Message):
    await message.answer(
        "🏢 ПРО ПІДПРИЄМСТВО\n\n"
        "ДМП «Івано-Франківськтеплокомуненерго»\n\n"
        "Основні напрямки діяльності:\n"
        "• Централізоване теплопостачання\n"
        "• Постачання гарячої води\n"
        "• Обслуговування теплових мереж\n"
        "• Усунення аварійних ситуацій\n\n"
        "🌐 https://tke.if.ua/\n\n"
        "TeploHelpBot — навчальний проєкт, "
        "створений під час проходження практики."
    )
# Пошук заявки за номером
@dp.message(Command("find"))
async def find_application(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("⛔ Доступ заборонено!")
        return

    args = message.text.split()

    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Введіть номер заявки: /find 2")
        return

    app_id = int(args[1])

    conn = sqlite3.connect("teplo.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, problem, address, created_at, status
        FROM applications
        WHERE id = ?
    """, (app_id,))

    app = cursor.fetchone()
    conn.close()

    if not app:
        await message.answer("❌ Заявку не знайдено.")
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔵 В обробці",
                    callback_data=f"status_{app[0]}_process"
                ),
                InlineKeyboardButton(
                    text="🟢 Виконана",
                    callback_data=f"status_{app[0]}_done"
                )
            ]
        ]
    )

    await message.answer(
        f"🔍 ЗНАЙДЕНО ЗАЯВКУ\n\n"
        f"Заявка №{app[0]}\n"
        f"Проблема: {app[1]}\n"
        f"Адреса: {app[2]}\n"
        f"Дата: {app[3]}\n"
        f"Статус: {app[4]}",
        reply_markup=keyboard
    )
# Статистика заявок
@dp.message(Command("stats"))
async def statistics(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("⛔ Доступ заборонено!")
        return

    conn = sqlite3.connect("teplo.db")
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM applications")
    total = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM applications WHERE status = ?",
        ("Нова",)
    )
    new = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM applications WHERE status = ?",
        ("В обробці",)
    )
    processing = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM applications WHERE status = ?",
        ("Виконана",)
    )
    completed = cursor.fetchone()[0]

    conn.close()

    percent = round(completed / total * 100, 1) if total else 0

    await message.answer(
        f"📊 СТАТИСТИКА ЗАЯВОК\n\n"
        f"📋 Всього заявок: {total}\n"
        f"🟡 Нові: {new}\n"
        f"🔵 В обробці: {processing}\n"
        f"🟢 Виконані: {completed}\n\n"
        f"📈 Відсоток виконання: {percent}%"
    )
@dp.message(Command("id"))
async def get_id(message: Message):
    await message.answer(
        f"Ваш Telegram ID: {message.from_user.id}"
    )
async def main():
    logging.basicConfig(level=logging.INFO)

    init_db()

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
