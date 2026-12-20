"""
Простой веб-сайт для регистрации с отправкой данных в Telegram-бот.
"""

from flask import Flask, render_template, request, jsonify
import requests
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

# Токен бота для отправки уведомлений
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "0").split(",") if x.strip()]

# Секретный ключ для защиты API (должен совпадать с .env)
API_SECRET = os.getenv("API_SECRET", "my_secret_key_123")


def send_to_telegram(chat_id, text):
    """Отправить сообщение в Telegram."""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML"
    }
    try:
        response = requests.post(url, data=data)
        return response.json()
    except Exception as e:
        print(f"Ошибка отправки в Telegram: {e}")
        return None


@app.route('/')
def index():
    """Главная страница с формой регистрации."""
    return render_template('index.html')


@app.route('/api/register', methods=['POST'])
def api_register():
    """API для регистрации с сайта."""
    # Проверка секретного ключа
    secret = request.headers.get('X-API-Secret')
    if secret != API_SECRET:
        return jsonify({"success": False, "message": "Неверный ключ доступа"}), 403

    try:
        data = request.json
        telegram_id = data.get('telegram_id')
        username = data.get('username', '')
        first_name = data.get('first_name', '')
        last_name = data.get('last_name', '')

        if not telegram_id:
            return jsonify({"success": False, "message": "Не указан Telegram ID"}), 400

        # Импортируем функции из бота
        from database import (
            register_user,
            is_user_registered,
            get_settings,
            get_registered_count,
            get_stats
        )

        # Проверяем, не зарегистрирован ли уже
        if is_user_registered(telegram_id):
            return jsonify({"success": False, "message": "Вы уже зарегистрированы!"}), 400

        # Проверяем, открыта ли регистрация
        settings = get_settings()
        if not settings or not settings['registration_open']:
            return jsonify({"success": False, "message": "Регистрация закрыта!"}), 400

        # Проверяем, есть ли свободные места
        count = get_registered_count()
        if count >= settings['total_slots']:
            return jsonify({"success": False, "message": "Все места заняты!"}), 400

        # Регистрируем пользователя
        result = register_user(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name
        )

        if result['success']:
            # Отправляем уведомление админам
            stats = get_stats()
            name = first_name
            if last_name:
                name += f" {last_name}"
            username_text = f"@{username}" if username else "без username"

            notification = (
                f"🌐 <b>Регистрация с сайта!</b>\n\n"
                f"👤 {name} ({username_text})\n"
                f"🆔 ID: {telegram_id}\n"
                f"🎨 Цвет: {result['color']}\n\n"
                f"📊 Статистика:\n"
                f"  Зарегистрировано: {stats['registered']}/{stats['total_slots']}\n"
                f"  Осталось: {stats['remaining']}"
            )

            for admin_id in ADMIN_IDS:
                send_to_telegram(admin_id, notification)

            return jsonify({
                "success": True,
                "message": result['message'],
                "color": result['color']
            })
        else:
            return jsonify({"success": False, "message": result['message']}), 400

    except Exception as e:
        print(f"Ошибка регистрации: {e}")
        return jsonify({"success": False, "message": "Ошибка сервера"}), 500


@app.route('/api/status', methods=['GET'])
def api_status():
    """API для получения статуса регистрации."""
    try:
        from database import get_stats

        stats = get_stats()
        return jsonify({
            "success": True,
            "total_slots": stats['total_slots'],
            "registered": stats['registered'],
            "remaining": stats['remaining'],
            "is_open": stats['is_open']
        })
    except Exception as e:
        print(f"Ошибка получения статуса: {e}")
        return jsonify({"success": False, "message": "Ошибка сервера"}), 500


if __name__ == '__main__':
    print("🌐 Веб-сайт запущен на http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)
