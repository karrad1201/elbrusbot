from __future__ import annotations

import json
import re
from typing import Optional, Dict, List

import aiohttp
from aiogram import types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from src.core.logg_cfg import info, error
from src.data.keyboards.support_keyb import main_menu_keyboard

# Разрешенные типы устройств
ALLOWED_DEVICE_TYPES = {'PC', 'SITE', 'ANDROID', 'IOS'}
AUTH_PATTERN = re.compile(
    r'^auth_(?P<deviceId>[^_]+)_(?P<deviceType>(?:PC|SITE|ANDROID|IOS))_'
    r'(?P<model>[^_]+)(?:_(?P<referralId>\d+))?$'
)

API_BASE_URL = 'https://api.elbrusvpn.pro'

_session: Optional[aiohttp.ClientSession] = None


async def get_session() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=10),
            headers={'Content-Type': 'application/json'}
        )
    return _session


async def close_session():
    global _session
    if _session and not _session.closed:
        await _session.close()
        _session = None


def get_sessions_keyboard(sessions: List[Dict]) -> InlineKeyboardMarkup:
    """Создает клавиатуру со списком сессий"""
    buttons = []
    for session in sessions:
        if not isinstance(session, dict):
            continue

        device_id = session.get('deviceId', 'N/A')  # Используем deviceId вместо model
        model = session.get('model', 'UNKNOWN').upper()

        button_text = f"{model}: {device_id[:8]}"
        buttons.append([
            InlineKeyboardButton(
                text=button_text,
                callback_data=f"remove_session:{device_id}"  # Передаём deviceId вместо model
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def check_user_registration(user_id: int, bot_state: 'SupportBot') -> bool:
    """Проверяет наличие активных сессий"""
    sessions = await get_user_sessions(str(user_id))
    return bool(sessions)


async def get_user_sessions(telegram_id: str) -> List[Dict[str, str]]:
    try:
        session = await get_session()
        async with session.get(f"{API_BASE_URL}/api/auth/session/{telegram_id}") as response:
            if response.status == 200:
                sessions = await response.json()
                if isinstance(sessions, list):
                    return [
                        {
                            'deviceId': session['deviceId'],
                            'deviceType': session.get('deviceType', 'UNKNOWN'),
                            'token': session.get('token', ''),
                            'model': session.get('model', 'N/A')
                        }
                        for session in sessions
                        if isinstance(session, dict) and 'deviceId' in session
                    ]
                return []
            else:
                error(f"Ошибка при получении сессий: {response.status}")
                return []
    except Exception as e:
        error(f"Ошибка при получении сессий пользователя: {str(e)}")
        return []


async def remove_session(telegram_id: int, device_id: str) -> bool:
    """
    Удаляет сессию пользователя по deviceId через POST /api/auth/session/delete
    Возвращает True если удаление успешно, False в случае ошибки
    """
    try:
        session = await get_session()
        payload = {
            "telegramId": str(telegram_id),  # Преобразуем int в string
            "deviceId": device_id
        }

        async with session.post(
                f"{API_BASE_URL}/api/auth/session/delete",
                json=payload
        ) as response:

            if response.status == 200:
                response_text = await response.text()
                if response_text == "Session has been deleted":
                    return True
                error(f"Неожиданный ответ сервера: {response_text}")
                return False

            elif response.status == 404:
                error(f"Сессия не найдена (404): telegram_id={telegram_id}, device_id={device_id}")
                return False

            else:
                error(f"Ошибка при удалении сессии: {response.status}")
                return False

    except Exception as e:
        error(f"Ошибка при удалении сессии: {str(e)}")
        return False


# Удаляем дублирующую функцию remove_session_new, так как она больше не нужна


async def handle_auth_command(message: types.Message) -> bool:
    """Обрабатывает команду авторизации с прямым deep link"""
    if not message.text:
        return False

    parts = message.text.split()
    if len(parts) < 2 or not parts[1].lstrip('/').startswith('auth_'):
        return False

    auth_cmd = parts[1].lstrip('/')
    match = AUTH_PATTERN.match(auth_cmd)
    if not match:
        await message.answer("❌ Неверный формат ссылки авторизации. Используйте только официальные ссылки.")
        return True

    device_type = match.group('deviceType')
    if device_type not in ALLOWED_DEVICE_TYPES:
        await message.answer("❌ Неподдерживаемый тип устройства. Используйте только официальные ссылки.")
        return True

    referral_id = match.group('referralId')

    user = message.from_user
    info(f"Получены данные пользователя: {user.model_dump_json(indent=2)}")

    try:
        session = await get_session()

        if device_type == 'SITE' and len(referral_id) > 4:
            payload = {
                "telegramId": str(user.id),
                "firstName": user.first_name,
                "lastName": user.last_name or "",
                "username": user.username or "",
                "deviceType": device_type,
                "refId": referral_id
            }
        elif device_type == 'SITE' and len(referral_id) < 5:
            payload = {
                "telegramId": str(user.id),
                "firstName": user.first_name,
                "lastName": user.last_name or "",
                "username": user.username or "",
                "deviceType": device_type
            }

        if len(referral_id) > 4 and device_type != 'SITE':
            payload = {
                "telegramId": str(user.id),
                "firstName": user.first_name,
                "lastName": user.last_name or "",
                "username": user.username or "",
                "deviceType": device_type,
                "deviceId": match.group('deviceId'),
                "model": match.group('model'),
                "refId": referral_id
            }
        elif len(referral_id) < 5 and device_type != 'SITE':
            payload = {
                "telegramId": str(user.id),
                "firstName": user.first_name,
                "lastName": user.last_name or "",
                "username": user.username or "",
                "deviceType": device_type,
                "deviceId": match.group('deviceId'),
                "model": match.group('model'),
            }

        async with session.post(f"{API_BASE_URL}/api/auth/", json=payload) as response:
            if response.status == 200:
                token = await response.text()
                if device_type == 'SITE':
                    auth_url = f"https://elbrusvpn.pro/auth={token}"
                else:
                    auth_url = f"https://bot.elbrusvpn.pro/app-auth?token={token}"

                keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Открыть в приложении", url=auth_url)]
                ])

                response_text = "<b>🌐 Процесс авторизации...</b>\n\n"
                if device_type == 'SITE':
                    response_text += "Чтобы продолжить авторизацию, нажмите кнопку снизу.\n"
                else:
                    response_text += "Чтобы продолжить авторизацию, нажмите кнопку снизу.\n\n– Если у вас возникли какие либо проблемы с авторизацией, напишите в поддержку.\n"

                await message.answer(
                    response_text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )

            elif await response.text() == "Session limit":
                await message.answer(
                    "❌ Лимит сессий достигнут. Используйте список сессий для управления или повысьте свой уровень подписки!")
            else:
                error_text = await response.text()
                await message.answer("❌ Ошибка авторизации. Попробуйте позже!")
                error(error_text)

    except Exception as e:
        error(f"Ошибка авторизации: {str(e)}")
        await message.answer("❌ Произошла ошибка, попробуйте позже!")

    return True
