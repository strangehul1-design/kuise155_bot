"""
Telegram-бот для регистрации пользователей с распределением цветов.
Админ-панель с настройкой количества слотов, управлением регистрацией.
"""

import os
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from dotenv import load_dotenv

from database import (
    init_db,
    get_settings,
    set_total_slots,
    set_registration_open,
    setup_color_distribution,
    reset_color_distribution,
    get_color_distribution,
    register_user,
    is_user_registered,
    get_registered_count,
    get_all_users,
    get_users_by_color,
    reset_all,
    create_session,
    get_stats,
    COLORS,
)

# Загрузка переменных окружения
load_dotenv()

# Настройка логирования
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ID администраторов (из переменных окружения, через запятую)
ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "0").split(",") if x.strip()]


def is_admin(user_id):
    """Проверка, является ли пользователь администратором."""
    return user_id in ADMIN_IDS


async def send_to_admins(bot, text, reply_markup=None):
    """Отправить сообщение всем администраторам."""
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(chat_id=admin_id, text=text, reply_markup=reply_markup)
        except Exception as e:
            logger.error(f"Не удалось отправить сообщение админу {admin_id}: {e}")


# ==================== КОМАНДЫ АДМИНА ====================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start - приветствие и главное меню."""
    user = update.effective_user

    if is_admin(user.id):
        await update.message.reply_text(
            f"👋 Привет, Администратор!\n\n"
            f"Вы вошли в панель управления ботом регистрации.\n\n"
            f"Используйте /admin для управления.",
            reply_markup=get_admin_keyboard()
        )
    else:
        await update.message.reply_text(
            f"👋 Привет, {user.first_name}!\n\n"
            f"Этот бот регистрирует участников и распределяет по цветам.\n\n"
            f"Используйте /register для регистрации.\n"
            f"Используйте /status чтобы проверить статус.",
        )


def get_admin_keyboard():
    """Клавиатура админ-панели."""
    stats = get_stats()

    status_text = "🟢 Открыта" if stats['is_open'] else "🔴 Закрыта"

    keyboard = [
        [InlineKeyboardButton("⚙️ Настроить слоты", callback_data="setup_slots")],
        [InlineKeyboardButton(
            "🔓 Открыть регистрацию" if not stats['is_open'] else "🔒 Закрыть регистрацию",
            callback_data="toggle_registration"
        )],
        [InlineKeyboardButton("📊 Статистика", callback_data="show_stats")],
        [InlineKeyboardButton("👥 Список участников", callback_data="show_users")],
        [InlineKeyboardButton("🎨 Распределение по цветам", callback_data="show_colors")],
        [InlineKeyboardButton("🔄 Полный сброс", callback_data="confirm_reset")],
        [InlineKeyboardButton("📋 История сессий", callback_data="show_sessions")],
    ]
    return InlineKeyboardMarkup(keyboard)


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /admin - панель администратора."""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ У вас нет прав администратора.")
        return

    await update.message.reply_text(
        "🔧 Панель администратора\n\nВыберите действие:",
        reply_markup=get_admin_keyboard()
    )


async def setup_slots_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /setup - быстрая настройка слотов."""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ У вас нет прав администратора.")
        return

    keyboard = []
    # Кнопки с предустановленными значениями (кратные 4)
    for count in [4, 8, 12, 16, 20, 24, 28, 32, 40, 48, 64]:
        per_color = count // 4
        keyboard.append([
            InlineKeyboardButton(
                f"{count} чел. (по {per_color} на цвет)",
                callback_data=f"set_slots_{count}"
            )
        ])
    keyboard.append([InlineKeyboardButton("✏️ Ввести своё число", callback_data="custom_slots")])
    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")])

    await update.message.reply_text(
        "📐 Выберите количество слотов для регистрации:\n\n"
        "(Число должно быть кратно 4, цвета распределятся поровну)",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# ==================== ОБРАБОТКА CALLBACK ЗАПРОСОВ ====================

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка нажатий на inline-кнопки."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    # Проверка прав админа для всех callback кроме регистрации
    if not data.startswith("register_") and not data.startswith("status_"):
        if not is_admin(user_id):
            await query.edit_message_text("⛔ У вас нет прав администратора.")
            return

    # ---- Админ-панель ----
    if data == "back_to_admin":
        await query.edit_message_text(
            "🔧 Панель администратора\n\nВыберите действие:",
            reply_markup=get_admin_keyboard()
        )

    elif data == "setup_slots":
        keyboard = []
        for count in [4, 8, 12, 16, 20, 24, 28, 32, 40, 48, 64]:
            per_color = count // 4
            keyboard.append([
                InlineKeyboardButton(
                    f"{count} чел. (по {per_color} на цвет)",
                    callback_data=f"set_slots_{count}"
                )
            ])
        keyboard.append([InlineKeyboardButton("✏️ Ввести своё число", callback_data="custom_slots")])
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")])

        await query.edit_message_text(
            "📐 Выберите количество слотов:\n\n"
            "(Число должно быть кратно 4)",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("set_slots_"):
        slots = int(data.split("_")[2])
        set_total_slots(slots)
        per_color = slots // 4

        # Настраиваем распределение цветов
        setup_color_distribution(slots)

        # Создаём новую сессию
        create_session(slots)

        await query.edit_message_text(
            f"✅ Установлено {slots} слотов!\n\n"
            f"Распределение цветов:\n"
            f"🔴 Красный: {per_color} чел.\n"
            f"🔵 Синий: {per_color} чел.\n"
            f"🟡 Жёлтый: {per_color} чел.\n"
            f"🟢 Зелёный: {per_color} чел.\n\n"
            f"Теперь откройте регистрацию кнопкой ниже.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔓 Открыть регистрацию", callback_data="toggle_registration")],
                [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
            ])
        )

    elif data == "custom_slots":
        context.user_data['waiting_for_slots'] = True
        await query.edit_message_text(
            "✏️ Введите количество слотов (должно быть кратно 4):\n\n"
            "Например: 32, 64, 100"
        )

    elif data == "toggle_registration":
        settings = get_settings()
        current_status = bool(settings['registration_open'])

        if not current_status:
            # Проверяем, настроены ли слоты
            if settings['total_slots'] == 0:
                await query.edit_message_text(
                    "⚠️ Сначала настройте количество слотов!",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("⚙️ Настроить слоты", callback_data="setup_slots")],
                        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
                    ])
                )
                return

            # Проверяем, есть ли уже зарегистрированные
            count = get_registered_count()
            if count >= settings['total_slots']:
                await query.edit_message_text(
                    "⚠️ Все места уже заняты! Сбросьте регистрацию для новой.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("🔄 Сброс", callback_data="confirm_reset")],
                        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
                    ])
                )
                return

        # Переключаем статус
        new_status = not current_status
        set_registration_open(new_status)

        status_text = "🟢 ОТКРЫТА" if new_status else "🔴 ЗАКРЫТА"
        stats = get_stats()

        await query.edit_message_text(
            f"✅ Регистрация {status_text}!\n\n"
            f"📊 Слоты: {stats['registered']}/{stats['total_slots']}\n"
            f"📝 Осталось мест: {stats['remaining']}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    "🔒 Закрыть регистрацию" if new_status else "🔓 Открыть регистрацию",
                    callback_data="toggle_registration"
                )],
                [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
            ])
        )

        # Уведомляем админов
        if new_status:
            await send_to_admins(
                context.bot,
                text=f"🔔 Регистрация ОТКРЫТА!\n\n"
                     f"📊 Свободных мест: {stats['remaining']} из {stats['total_slots']}"
            )

    elif data == "show_stats":
        stats = get_stats()
        status = "🟢 Открыта" if stats['is_open'] else "🔴 Закрыта"

        dist_text = ""
        for d in stats['distribution']:
            dist_text += f"  {d['color_name']}: {d['remaining']} из {d['total']}\n"

        await query.edit_message_text(
            f"📊 Статистика регистрации\n\n"
            f"Статус: {status}\n"
            f"Всего слотов: {stats['total_slots']}\n"
            f"Зарегистрировано: {stats['registered']}\n"
            f"Осталось мест: {stats['remaining']}\n\n"
            f"🎨 Распределение цветов:\n{dist_text if dist_text else '  Не настроено'}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
            ])
        )

    elif data == "show_users":
        users = get_all_users()
        if not users:
            await query.edit_message_text(
                "👥 Пока никто не зарегистрировался.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
                ])
            )
            return

        text = f"👥 Зарегистрированные ({len(users)}):\n\n"
        for i, user in enumerate(users, 1):
            name = user['first_name'] or ""
            if user['last_name']:
                name += f" {user['last_name']}"
            username = f"@{user['username']}" if user['username'] else "без username"
            text += f"{i}. {name} ({username}) - {user['color']}\n"

        # Разбиваем на части если текст слишком длинный
        if len(text) > 4000:
            parts = [text[i:i+4000] for i in range(0, len(text), 4000)]
            for part in parts[:-1]:
                await send_to_admins(context.bot, text=part)
            text = parts[-1]

        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
            ])
        )

    elif data == "show_colors":
        users_by_color = get_users_by_color()

        text = "🎨 Распределение по цветам:\n\n"
        for color, users in users_by_color.items():
            text += f"{color} ({len(users)} чел.):\n"
            for user in users:
                name = user['first_name'] or ""
                if user['last_name']:
                    name += f" {user['last_name']}"
                username = f"@{user['username']}" if user['username'] else ""
                text += f"  • {name} {username}\n"
            text += "\n"

        if len(text) > 4000:
            parts = [text[i:i+4000] for i in range(0, len(text), 4000)]
            for part in parts[:-1]:
                await send_to_admins(context.bot, text=part)
            text = parts[-1]

        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
            ])
        )

    elif data == "confirm_reset":
        await query.edit_message_text(
            "⚠️ ВНИМАНИЕ!\n\n"
            "Вы собираетесь сбросить ВСЕ данные:\n"
            "• Удалить всех зарегистрированных\n"
            "• Сбросить настройки слотов\n"
            "• Закрыть регистрацию\n\n"
            "Это действие необратимо!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ Да, сбросить всё", callback_data="do_reset")],
                [InlineKeyboardButton("❌ Отмена", callback_data="back_to_admin")]
            ])
        )

    elif data == "do_reset":
        reset_all()
        await query.edit_message_text(
            "🔄 Все данные сброшены!\n\nРегистрация закрыта, все пользователи удалены.",
            reply_markup=get_admin_keyboard()
        )

    elif data == "show_sessions":
        # Показываем текущую статистику как информацию о сессии
        stats = get_stats()
        await query.edit_message_text(
            f"📋 Текущая сессия:\n\n"
            f"Слотов: {stats['total_slots']}\n"
            f"Занято: {stats['registered']}\n"
            f"Свободно: {stats['remaining']}\n"
            f"Статус: {'🟢 Открыта' if stats['is_open'] else '🔴 Закрыта'}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
            ])
        )

    # ---- Регистрация пользователя ----
    elif data == "register_start":
        user = query.from_user
        settings = get_settings()

        if not settings or not settings['registration_open']:
            await query.edit_message_text(
                "🔴 Регистрация сейчас закрыта.\n\nПодождите, пока администратор откроет её.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📊 Проверить статус", callback_data="status_check")]
                ])
            )
            return

        if is_user_registered(user.id):
            await query.edit_message_text(
                "✅ Вы уже зарегистрированы!\n\nПовторная регистрация невозможна.",
            )
            return

        count = get_registered_count()
        if count >= settings['total_slots']:
            await query.edit_message_text(
                "😔 К сожалению, все места уже заняты.\n\nРегистрация завершена.",
            )
            return

        # Подтверждение регистрации
        await query.edit_message_text(
            f"📝 Регистрация\n\n"
            f"После регистрации вам будет случайным образом назначен один из цветов:\n"
            f"🔴 Красный | 🔵 Синий | 🟡 Жёлтый | 🟢 Зелёный\n\n"
            f"Свободных мест: {settings['total_slots'] - count} из {settings['total_slots']}\n\n"
            f"Подтвердите регистрацию:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ Зарегистрироваться", callback_data="register_confirm")],
                [InlineKeyboardButton("❌ Отмена", callback_data="register_cancel")]
            ])
        )

    elif data == "register_confirm":
        user = query.from_user
        result = register_user(
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name
        )

        if result['success']:
            # Сообщение пользователю
            stats = get_stats()
            await query.edit_message_text(
                f"🎉 {result['message']}\n\n"
                f"📊 Осталось мест: {stats['remaining']} из {stats['total_slots']}",
            )

            # Уведомление админу
            name = user.first_name or ""
            if user.last_name:
                name += f" {user.last_name}"
            username_text = f"@{user.username}" if user.username else "без username"

            # Формируем красивое уведомление
            dist = get_color_distribution()
            dist_text = ""
            for d in dist:
                dist_text += f"  {d['color_name']}: осталось {d['remaining']}\n"

            await send_to_admins(
                context.bot,
                text=f"🆕 Новая регистрация!\n\n"
                     f"👤 {name} ({username_text})\n"
                     f"🆔 ID: {user.id}\n"
                     f"🎨 Цвет: {result['color']}\n\n"
                     f"📊 Статистика:\n"
                     f"  Зарегистрировано: {stats['registered']}/{stats['total_slots']}\n"
                     f"  Осталось: {stats['remaining']}\n\n"
                     f"🎨 Распределение:\n{dist_text}"
            )

            # Если регистрация заполнена - уведомление
            if stats['remaining'] == 0:
                await send_to_admins(
                    context.bot,
                    text=f"🏁 Регистрация ЗАПОЛНЕНА!\n\n"
                         f"Все {stats['total_slots']} мест заняты.\n"
                         f"Регистрация автоматически закрыта."
                )
        else:
            await query.edit_message_text(f"❌ {result['message']}")

    elif data == "register_cancel":
        await query.edit_message_text("❌ Регистрация отменена.")

    elif data == "status_check":
        settings = get_settings()
        if not settings or settings['total_slots'] == 0:
            await query.edit_message_text(
                "📊 Регистрация ещё не настроена администратором."
            )
            return

        count = get_registered_count()
        status = "🟢 Открыта" if settings['registration_open'] else "🔴 Закрыта"
        registered = "✅ Да" if is_user_registered(query.from_user.id) else "❌ Нет"

        await query.edit_message_text(
            f"📊 Статус регистрации\n\n"
            f"Статус: {status}\n"
            f"Мест занято: {count}/{settings['total_slots']}\n"
            f"Свободно: {settings['total_slots'] - count}\n"
            f"Вы зарегистрированы: {registered}"
        )


# ==================== ОБРАБОТКА ТЕКСТОВЫХ СООБЩЕНИЙ ====================

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка текстовых сообщений (для ввода произвольных значений)."""
    user_id = update.effective_user.id

    # Ожидание ввода количества слотов
    if context.user_data.get('waiting_for_slots'):
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет прав администратора.")
            context.user_data['waiting_for_slots'] = False
            return

        try:
            slots = int(update.message.text.strip())
            if slots <= 0 or slots % 4 != 0:
                await update.message.reply_text(
                    "❌ Число должно быть положительным и кратным 4!\n\nПопробуйте снова:"
                )
                return

            set_total_slots(slots)
            per_color = slots // 4
            setup_color_distribution(slots)
            create_session(slots)

            context.user_data['waiting_for_slots'] = False

            await update.message.reply_text(
                f"✅ Установлено {slots} слотов!\n\n"
                f"🎨 Распределение:\n"
                f"🔴 Красный: {per_color} чел.\n"
                f"🔵 Синий: {per_color} чел.\n"
                f"🟡 Жёлтый: {per_color} чел.\n"
                f"🟢 Зелёный: {per_color} чел.\n\n"
                f"Теперь откройте регистрацию.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔓 Открыть регистрацию", callback_data="toggle_registration")],
                    [InlineKeyboardButton("🔙 Назад", callback_data="back_to_admin")]
                ])
            )
        except ValueError:
            await update.message.reply_text(
                "❌ Введите корректное число!\n\nПопробуйте снова:"
            )


# ==================== КОМАНДЫ ПОЛЬЗОВАТЕЛЕЙ ====================

async def register_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /register - регистрация."""
    user = update.effective_user
    settings = get_settings()

    if not settings or not settings['registration_open']:
        await update.message.reply_text(
            "🔴 Регистрация сейчас закрыта.\n\nПодождите, пока администратор откроет её."
        )
        return

    if is_user_registered(user.id):
        await update.message.reply_text(
            "✅ Вы уже зарегистрированы!\n\nПовторная регистрация невозможна."
        )
        return

    count = get_registered_count()
    if count >= settings['total_slots']:
        await update.message.reply_text(
            "😔 К сожалению, все места уже заняты."
        )
        return

    # Показываем кнопку регистрации
    await update.message.reply_text(
        f"📝 Регистрация доступна!\n\n"
        f"Свободных мест: {settings['total_slots'] - count} из {settings['total_slots']}\n\n"
        f"Вам будет назначен случайный цвет.",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Зарегистрироваться", callback_data="register_confirm")],
            [InlineKeyboardButton("❌ Отмена", callback_data="register_cancel")]
        ])
    )


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /status - проверка статуса."""
    settings = get_settings()
    if not settings or settings['total_slots'] == 0:
        await update.message.reply_text(
            "📊 Регистрация ещё не настроена администратором."
        )
        return

    count = get_registered_count()
    status = "🟢 Открыта" if settings['registration_open'] else "🔴 Закрыта"
    registered = "✅ Да" if is_user_registered(update.effective_user.id) else "❌ Нет"

    await update.message.reply_text(
        f"📊 Статус регистрации\n\n"
        f"Статус: {status}\n"
        f"Мест занято: {count}/{settings['total_slots']}\n"
        f"Свободно: {settings['total_slots'] - count}\n"
        f"Вы зарегистрированы: {registered}"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /help - справка."""
    if is_admin(update.effective_user.id):
        await update.message.reply_text(
            "📖 Команды администратора:\n\n"
            "/admin - Панель управления\n"
            "/setup - Настроить количество слотов\n"
            "/help - Эта справка\n\n"
            "📖 Команды пользователей:\n\n"
            "/register - Зарегистрироваться\n"
            "/status - Проверить статус\n"
            "/start - Начало"
        )
    else:
        await update.message.reply_text(
            "📖 Доступные команды:\n\n"
            "/register - Зарегистрироваться\n"
            "/status - Проверить статус\n"
            "/start - Начало"
        )


# ==================== РЕГИСТРАЦИЯ С САЙТА ====================

def register_from_website(telegram_id, username, first_name, last_name):
    """Регистрация пользователя с сайта."""
    result = register_user(
        telegram_id=telegram_id,
        username=username,
        first_name=first_name,
        last_name=last_name
    )
    return result


# ==================== ЗАПУСК БОТА ====================

def main():
    """Запуск бота."""
    # Инициализация БД
    init_db()

    # Проверка токена
    token = os.getenv("BOT_TOKEN")
    if not token:
        logger.error("BOT_TOKEN не установлен! Создайте файл .env")
        return

    if not ADMIN_IDS or ADMIN_IDS == [0]:
        logger.error("ADMIN_IDS не установлены! Создайте файл .env")
        return

    # Создание приложения
    app = Application.builder().token(token).build()

    # Обработчики команд
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin67", admin_command))
    app.add_handler(CommandHandler("setup", setup_slots_command))
    app.add_handler(CommandHandler("register", register_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("help", help_command))

    # Обработчик callback-кнопок
    app.add_handler(CallbackQueryHandler(button_handler))

    # Обработчик текстовых сообщений
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    # Запуск
    logger.info("Бот запущен!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
