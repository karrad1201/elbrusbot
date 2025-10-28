import logging
from aiogram import types, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message as TelegramMessage
import time

from src.core.logg_cfg import info, warn, error, critical
from src.data.keyboards.support_keyb import welcome_inline_keyboard

async def setup_admin_handlers(router: Router, bot_state) -> None:
    """Настраивает обработчики для администраторов"""
    
    @router.message(Command("open_appeals"))
    async def cmd_open_appeals(message: TelegramMessage) -> None:
        """Показывает список непринятых обращений (только для админов)"""
        info(f"Получена команда open_appeals от пользователя {message.from_user.id}")

        if not bot_state or not bot_state.db:
            error("Bot state или database не инициализированы")
            await message.answer("Ошибка инициализации бота")
            return

        user_id = message.from_user.id
        admins = await bot_state.db.get_admins()
        if admins is None:
            admins = []
        admin_ids = {admin['user_id'] for admin in admins}
        info(f"Список админов: {admin_ids}")
        info(f"Текущий пользователь {user_id} {'является' if user_id in admin_ids else 'не является'} админом")

        if user_id not in admin_ids:
            info(f"Пользователь {user_id} не является админом, игнорируем команду")
            return

        appeals = await bot_state.db.get_open_appeals()
        info(f"Получено {len(appeals) if appeals else 0} открытых обращений")

        if not appeals:
            await message.answer("На данный момент нет открытых обращений")
            return

        for appeal in appeals:
            try:
                message_text = f"""🆕 Новое обращение #{appeal['id']}

👤 От: {appeal.get('name', 'Аноним')}
📝 Тема: {appeal['theme']}

📋 Описание проблемы:
{appeal['description']}

Нажмите кнопку ниже, чтобы принять обращение."""

                keyboard = types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(
                            text='Принять обращение',
                            callback_data=f'accept_appeal:{appeal["id"]}'
                        )]
                    ]
                )

                sent_message = await message.answer(message_text, reply_markup=keyboard)

                await bot_state.db.add_message(
                    appeal_id=appeal['id'],
                    user_id=user_id,
                    message_id=sent_message.message_id,
                    text=f"Новое обращение #{appeal['id']}",
                    is_notification=True
                )

                info(f"Отправлено обращение #{appeal['id']} пользователю {user_id}")
            except Exception as e:
                error(f"Ошибка при получении списка открытых обращений: {str(e)}")
                await message.answer("Произошла ошибка при получении списка обращений")

    @router.message(Command("unban"))
    async def cmd_unban(message: types.Message) -> None:
        if not bot_state or not bot_state.db:
            await message.answer("Ошибка инициализации бота")
            return

        user_id = message.from_user.id

        # Получаем информацию об админах
        admins = await bot_state.db.get_admins()
        if admins is None:
            admins = []
        admin_info = {admin['user_id']: admin['role'] for admin in admins}

        # Проверяем, является ли пользователь супер-админом
        if user_id not in admin_info or admin_info[user_id] != 'admin':
            await message.answer("Эта команда доступна только администраторам")
            return

        try:
            target_user_id = int(message.text.split()[1])
            info(f"Попытка разбана пользователя {target_user_id} от админа {user_id}")
        except (IndexError, ValueError):
            await message.answer("Использование: /unban <user_id>")
            return

        try:
            success = await bot_state.db.unban_user(target_user_id)
            if success:
                if 'banned_users' in bot_state.cache:
                    bot_state.cache['banned_users'].discard(target_user_id)
                    bot_state.cache['last_update'] = time.time()
                await message.answer(f"Пользователь {target_user_id} разбанен")
            else:
                await message.answer("Не удалось разбанить пользователя")
        except Exception as e:
            error(f"Ошибка при разбане пользователя: {str(e)}")
            await message.answer("Произошла ошибка при выполнении команды")

    @router.message(Command("ban"))
    async def cmd_ban(message: types.Message) -> None:
        if not bot_state or not bot_state.db:
            await message.answer("Ошибка инициализации бота")
            return

        user_id = message.from_user.id

        # Получаем информацию об админах
        admins = await bot_state.db.get_admins()
        if admins is None:
            admins = []
        admin_info = {admin['user_id']: admin['role'] for admin in admins}

        # Проверяем, является ли пользователь супер-админом
        if user_id not in admin_info or admin_info[user_id] != 'admin':
            await message.answer("Эта команда доступна только администраторам")
            return

        # Определяем, кого банить
        args = message.text.split()
        target_user_id = None
        if len(args) > 1:
            # Если указан user_id
            try:
                target_user_id = int(args[1])
            except ValueError:
                await message.answer("Использование: /ban <user_id>")
                return
        else:
            # Если не указан user_id, ищем пользователя из текущего обращения
            appeal_data = await bot_state.get_active_appeal(user_id)
            if not appeal_data:
                await message.answer("Нет активного обращения для бана. Укажите user_id: /ban <user_id>")
                return
            _, appeal = appeal_data
            target_user_id = appeal.get('user_id')
            if not target_user_id:
                await message.answer("Не удалось определить пользователя для бана.")
                return

        # Баним пользователя
        try:
            success = await bot_state.db.ban_user(target_user_id)
            if success:
                if 'banned_users' in bot_state.cache:
                    bot_state.cache['banned_users'].add(target_user_id)
                    bot_state.cache['last_update'] = time.time()
                # Закрываем активное обращение пользователя, если есть
                user_appeals = await bot_state.db.get_user_active_appeals(target_user_id)
                if user_appeals:
                    for appeal in user_appeals:
                        await bot_state.db.update_appeal_status(appeal['id'], 'closed')
                        # Пытаемся уведомить пользователя о бане
                        try:
                            await bot_state.bot.send_message(
                                chat_id=target_user_id,
                                text=f"Ваше обращение #{appeal['id']} закрыто. Вы забанены и не можете пользоваться поддержкой."
                            )
                        except Exception as e:
                            error(f"Не удалось отправить сообщение о бане пользователю {target_user_id}: {str(e)}")
                await message.answer(f"Пользователь {target_user_id} забанен. Все его обращения закрыты.")
            else:
                await message.answer("Не удалось забанить пользователя")
        except Exception as e:
            error(f"Ошибка при бане пользователя: {str(e)}")
            await message.answer("Произошла ошибка при выполнении команды") 