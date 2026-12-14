"""
Модуль для работы с базой данных SQLite.
Управляет регистрацией пользователей, слотами и распределением цветов.
"""

import sqlite3
import random
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "bot_database.db")

# Доступные цвета
COLORS = ["🔴 Красный", "🔵 Синий", "🟡 Жёлтый", "🟢 Зелёный"]
COLOR_KEYS = ["red", "blue", "yellow", "green"]


def get_connection():
    """Получить соединение с базой данных."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Инициализация базы данных - создание таблиц."""
    conn = get_connection()
    cursor = conn.cursor()

    # Таблица настроек
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            total_slots INTEGER DEFAULT 0,
            registration_open INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Таблица зарегистрированных пользователей
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE NOT NULL,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            color TEXT,
            registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Таблица распределения цветов (сколько осталось каждого цвета)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS color_distribution (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            color_key TEXT UNIQUE NOT NULL,
            color_name TEXT NOT NULL,
            total INTEGER DEFAULT 0,
            remaining INTEGER DEFAULT 0
        )
    """)

    # Таблица сессий регистрации (история)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            total_slots INTEGER NOT NULL,
            started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            ended_at TIMESTAMP,
            is_active INTEGER DEFAULT 1
        )
    """)

    # Инициализация настроек если пусто
    cursor.execute("SELECT COUNT(*) FROM settings")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO settings (total_slots, registration_open) VALUES (0, 0)")

    conn.commit()
    conn.close()


def get_settings():
    """Получить текущие настройки."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM settings ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def set_total_slots(total_slots):
    """Установить общее количество слотов."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE settings SET total_slots = ?", (total_slots,))
    conn.commit()
    conn.close()


def set_registration_open(is_open):
    """Открыть или закрыть регистрацию."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE settings SET registration_open = ?", (1 if is_open else 0,))
    conn.commit()
    conn.close()


def reset_color_distribution():
    """Сбросить распределение цветов."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM color_distribution")
    conn.commit()
    conn.close()


def setup_color_distribution(total_slots):
    """Настроить распределение цветов на основе количества слотов."""
    per_color = total_slots // 4  # Количество на каждый цвет

    conn = get_connection()
    cursor = conn.cursor()

    # Удаляем старое распределение
    cursor.execute("DELETE FROM color_distribution")

    # Создаём новое
    for i, (key, name) in enumerate(zip(COLOR_KEYS, COLORS)):
        cursor.execute(
            "INSERT INTO color_distribution (color_key, color_name, total, remaining) VALUES (?, ?, ?, ?)",
            (key, name, per_color, per_color)
        )

    conn.commit()
    conn.close()

    return per_color


def get_color_distribution():
    """Получить текущее распределение цветов."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM color_distribution")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def is_user_registered(telegram_id):
    """Проверить, зарегистрирован ли пользователь."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    conn.close()
    return row is not None


def get_registered_count():
    """Получить количество зарегистрированных пользователей."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    count = cursor.fetchone()[0]
    conn.close()
    return count


def get_available_colors():
    """Получить список цветов, которые ещё есть в наличии."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM color_distribution WHERE remaining > 0")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def assign_random_color():
    """Случайным образом выбрать цвет из доступных."""
    available = get_available_colors()
    if not available:
        return None

    # Выбираем случайный цвет
    chosen = random.choice(available)

    # Уменьшаем количество оставшихся
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE color_distribution SET remaining = remaining - 1 WHERE color_key = ?",
        (chosen['color_key'],)
    )
    conn.commit()
    conn.close()

    return chosen


def register_user(telegram_id, username, first_name, last_name):
    """Зарегистрировать пользователя с назначением цвета."""
    # Проверяем, не зарегистрирован ли уже
    if is_user_registered(telegram_id):
        return {"success": False, "message": "Вы уже зарегистрированы!"}

    # Проверяем, открыта ли регистрация
    settings = get_settings()
    if not settings or not settings['registration_open']:
        return {"success": False, "message": "Регистрация закрыта!"}

    # Проверяем, есть ли свободные места
    registered_count = get_registered_count()
    if registered_count >= settings['total_slots']:
        return {"success": False, "message": "Все места заняты!"}

    # Назначаем случайный цвет
    color = assign_random_color()
    if not color:
        return {"success": False, "message": "Все цвета распределены!"}

    # Регистрируем пользователя
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO users (telegram_id, username, first_name, last_name, color) VALUES (?, ?, ?, ?, ?)",
        (telegram_id, username, first_name, last_name, color['color_name'])
    )
    conn.commit()
    conn.close()

    # Проверяем, не заполнены ли все места - если да, закрываем регистрацию
    new_count = get_registered_count()
    if new_count >= settings['total_slots']:
        set_registration_open(False)

    return {
        "success": True,
        "message": f"Вы успешно зарегистрированы! Ваш цвет: {color['color_name']}",
        "color": color['color_name'],
        "user": {
            "telegram_id": telegram_id,
            "username": username,
            "first_name": first_name,
            "last_name": last_name
        }
    }


def get_all_users():
    """Получить всех зарегистрированных пользователей."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users ORDER BY registered_at ASC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_users_by_color():
    """Получить пользователей, сгруппированных по цветам."""
    conn = get_connection()
    cursor = conn.cursor()

    result = {}
    for color in COLORS:
        cursor.execute("SELECT * FROM users WHERE color = ? ORDER BY registered_at ASC", (color,))
        rows = cursor.fetchall()
        result[color] = [dict(row) for row in rows]

    conn.close()
    return result


def reset_all():
    """Полный сброс - удалить всех пользователей и настройки."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users")
    cursor.execute("DELETE FROM color_distribution")
    cursor.execute("UPDATE settings SET total_slots = 0, registration_open = 0")
    conn.commit()
    conn.close()


def create_session(total_slots):
    """Создать новую сессию регистрации."""
    conn = get_connection()
    cursor = conn.cursor()

    # Закрываем предыдущую активную сессию
    cursor.execute("UPDATE sessions SET is_active = 0, ended_at = ? WHERE is_active = 1",
                   (datetime.now().isoformat(),))

    # Создаём новую
    cursor.execute("INSERT INTO sessions (total_slots, is_active) VALUES (?, 1)", (total_slots,))
    session_id = cursor.lastrowid

    conn.commit()
    conn.close()
    return session_id


def get_stats():
    """Получить статистику регистрации."""
    settings = get_settings()
    registered = get_registered_count()
    total = settings['total_slots'] if settings else 0
    distribution = get_color_distribution()

    return {
        "total_slots": total,
        "registered": registered,
        "remaining": total - registered,
        "is_open": bool(settings['registration_open']) if settings else False,
        "distribution": distribution
    }
