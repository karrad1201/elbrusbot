from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from typing import Dict, Any


def get_admin_panel_keyboard(admin_data: Dict[str, Any]) -> InlineKeyboardMarkup:
    """Создает клавиатуру админ-панели в зависимости от роли"""
    role = admin_data.get('role', '')

    # Базовые кнопки для всех админов
    keyboard = [
        [InlineKeyboardButton(text='📝 Активные обращения', callback_data='admin:active_appeals')],
        [InlineKeyboardButton(text='📊 История обращений (24ч)', callback_data='admin:recent_appeals')],
        [InlineKeyboardButton(text='📚 База знаний', callback_data='admin:knowledge_base')]
    ]

    # Дополнительные кнопки для tech и admin
    if role in ['tech', 'admin']:
        keyboard.extend([
            [InlineKeyboardButton(text='🖥 Ноды', callback_data='admin:nodes')],
            [InlineKeyboardButton(text='⚙️ Настройки', callback_data='admin:settings')]
        ])

    # Дополнительные кнопки для admin
    if role == 'admin':
        keyboard.extend([
            [InlineKeyboardButton(text='👥 Управление админами', callback_data='admin:manage_admins')],
            [InlineKeyboardButton(text='📨 Рассылка', callback_data='admin:broadcast')]
        ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_admin_info_text(admin_data: Dict[str, Any]) -> str:
    """Форматирует информацию об админе"""
    role_display = {
        'agent': '👨‍💻 Агент поддержки',
        'tech': '🔧 Технический специалист',
        'admin': '👑 Администратор'
    }.get(admin_data.get('role', ''), '❓ Неизвестная роль')

    return (
        f"<b>Панель управления</b>\n\n"
        f"👤 <b>Имя:</b> {admin_data.get('name', 'Не указано')}\n"
        f"🆔 <b>ID:</b> {admin_data.get('id', 'Не указано')}\n"
        f"🔑 <b>User ID:</b> {admin_data.get('user_id', 'Не указано')}\n"
        f"👮 <b>Роль:</b> {role_display}\n"
    )


# Клавиатуры для подразделов
nodes_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='📊 Статистика нод', callback_data='nodes:stats')],
        [InlineKeyboardButton(text='⚙️ Настройки нод', callback_data='nodes:settings')],
        [InlineKeyboardButton(text='🔄 Перезапуск нод', callback_data='nodes:restart')],
        [InlineKeyboardButton(text='◀️ Назад', callback_data='admin:back')]
    ]
)

manage_admins_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='➕ Добавить агента', callback_data='admin:add_admin')],
        [InlineKeyboardButton(text='⚙️ Управление админом', callback_data='admin:manage_admin')],
        [InlineKeyboardButton(text='◀️ Назад', callback_data='admin:back')]
    ]
)

broadcast_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='📨 Новая рассылка', callback_data='broadcast:new')],
        [InlineKeyboardButton(text='◀️ Назад', callback_data='admin:back')]
    ]
)

knowledge_base_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='📝 Добавить статью', callback_data='kb:add')],
        [InlineKeyboardButton(text='📚 Список статей', callback_data='kb:list')],
        [InlineKeyboardButton(text='✏️ Редактировать', callback_data='kb:edit')],
        [InlineKeyboardButton(text='◀️ Назад', callback_data='admin:back')]
    ]
)

appeals_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='📊 Статистика обращений', callback_data='appeals:stats')],
        [InlineKeyboardButton(text='🔍 Поиск обращений', callback_data='appeals:search')],
        [InlineKeyboardButton(text='📈 Графики', callback_data='appeals:graphs')],
        [InlineKeyboardButton(text='◀️ Назад', callback_data='admin:back')]
    ]
)

settings_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='🔔 Уведомления о новых обращениях', callback_data='settings:notifications')],
        [InlineKeyboardButton(text='◀️ Назад', callback_data='admin:back')]
    ]
)

notification_settings_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='✅ Включить уведомления', callback_data='settings:notifications:on')],
        [InlineKeyboardButton(text='❌ Отключить уведомления', callback_data='settings:notifications:off')],
        [InlineKeyboardButton(text='◀️ Назад', callback_data='admin:settings')]
    ]
)

back_to_admin_list_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='Назад', callback_data='admin:manage_admins')]
    ]
)