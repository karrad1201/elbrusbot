import logging
from aiogram import types, Router, F
from aiogram.fsm.context import FSMContext
from .auth_handlers import get_user_sessions, get_sessions_keyboard

from src.core.logg_cfg import info, warn, error, critical
from src.data.keyboards.support_keyb import welcome_inline_keyboard
from src.bots.support.handlers.auth_handlers import remove_session as api_remove_session


async def setup_callback_handlers(router: Router, bot_state) -> None:
    """Настраивает обработчики callback-запросов"""

    @router.callback_query(F.data.startswith('accept_appeal:'))
    async def accept_appeal(callback: types.CallbackQuery) -> None:
        """Обработчик принятия обращения"""
        if not bot_state or not bot_state.db:
            await callback.message.answer("Ошибка инициализации бота")
            await callback.answer()
            return

        user_id = callback.from_user.id
        appeal_id = int(callback.data.split(':')[1])

        try:
            # Проверяем, является ли пользователь админом
            admins = await bot_state.db.get_admins()
            if admins is None:
                admins = []
            admin_ids = {admin['user_id'] for admin in admins}
            if user_id not in admin_ids:
                await callback.answer("У вас нет доступа к этой команде", show_alert=True)
                return

            # Получаем внутренний ID администратора
            admin_data = await bot_state.db.get_admin_by_user_id(user_id)
            if not admin_data or 'id' not in admin_data:
                await callback.answer("Ошибка: Не удалось получить данные администратора.", show_alert=True)
                return
            agent_db_id = admin_data['id']

            # Проверяем, не принято ли уже обращение
            appeal = await bot_state.db.get_appeal(appeal_id)
            if not appeal:
                await callback.answer("Обращение не найдено", show_alert=True)
                return

            if appeal.get('agent_id'):
                await callback.answer("Это обращение уже принято другим агентом", show_alert=True)
                return

            # Принимаем обращение
            success = await bot_state.db.accept_appeal(appeal_id, agent_db_id)
            if success:
                # Отправляем уведомление пользователю
                user_message = f"""💬 Агент поддержки уже здесь и изучает ваш вопрос.

Если поняли, что проблема решена или не актуальна — /stop. Так вы прекратите диалог."""
                await bot_state.bot.send_message(chat_id=appeal['user_id'], text=user_message)

                # Отправляем стикер
                await bot_state.bot.send_sticker(
                    chat_id=appeal['user_id'],
                    sticker='CAACAgIAAxkBAAEOi95oMFEAAcgO-YbH4g76A2cfNt3zXzUAAgIBAAJWnb0KTuJsgctA5P82BA'
                )

                # Получаем все сообщения-уведомления об этом обращении
                notifications = await bot_state.db.get_notification_messages(appeal_id)
                info(f"Получено {len(notifications) if notifications else 0} уведомлений для обращения {appeal_id}")

                # Получаем user_id и username пользователя обращения
                user_id_of_appeal = appeal.get('user_id')
                username = None
                if user_id_of_appeal:
                    try:
                        user_obj = await bot_state.bot.get_chat(user_id_of_appeal)
                        username = user_obj.username
                    except Exception:
                        username = None

                # Формируем новый текст сообщения
                new_text = f"""Обращение #{appeal_id}
Тема: {appeal['theme']}
От: {appeal.get('name', 'Аноним')}
🆔 Telegram ID: {user_id_of_appeal}"""
                if username:
                    new_text += f"\n🔗 Username: @{username}"
                new_text += f"\nСтатус: в процессе (принято администратором {callback.from_user.full_name})"""

                # Обновляем все сообщения-уведомления
                for notification in notifications:
                    try:
                        info(
                            f"Обновление уведомления: user_id={notification['user_id']}, message_id={notification['message_id']}")
                        try:
                            await bot_state.bot.edit_message_text(
                                chat_id=notification['user_id'],
                                message_id=notification['message_id'],
                                text=new_text,
                                reply_markup=None
                            )
                            info(f"Уведомление успешно обновлено для user_id={notification['user_id']}")
                        except Exception as e:
                            if "message is not modified" in str(e).lower():
                                info(f"Сообщение не требует обновления для user_id={notification['user_id']}")
                            else:
                                raise
                    except Exception as e:
                        error(f"Не удалось обновить сообщение уведомления у агента {notification['user_id']}: {str(e)}")
                        error(f"Ошибка при принятии обращения {appeal_id}: {str(e)}")

                await callback.answer("Вы приняли обращение")
            else:
                await callback.answer("Не удалось принять обращение", show_alert=True)

        except Exception as e:
            error(f"Ошибка при принятии обращения {appeal_id}: {str(e)}")
            await callback.answer("Произошла ошибка при принятии обращения", show_alert=True)

    @router.callback_query(F.data.startswith('close_appeal:'))
    async def close_appeal(callback: types.CallbackQuery) -> None:
        """Обработчик закрытия обращения"""
        if not bot_state or not bot_state.db:
            await callback.message.answer("Ошибка инициализации бота")
            await callback.answer()
            return

        user_id = callback.from_user.id
        appeal_id = int(callback.data.split(':')[1])

        try:
            # Проверяем, является ли пользователь админом
            admins = await bot_state.db.get_admins()
            if admins is None:
                admins = []
            admin_ids = {admin['user_id'] for admin in admins}
            if user_id not in admin_ids:
                await callback.answer("У вас нет доступа к этой команде", show_alert=True)
                return

            # Проверяем, является ли пользователь агентом этого обращения
            appeal = await bot_state.db.get_appeal(appeal_id)
            if not appeal:
                await callback.answer("Обращение не найдено", show_alert=True)
                return

            if appeal.get('agent_id') != user_id:
                await callback.answer("Вы не являетесь агентом этого обращения", show_alert=True)
                return

            # Закрываем обращение
            success = await bot_state.db.close_appeal(appeal_id)
            if success:
                # Отправляем уведомление пользователю
                user_message = f"""✅ Ваше обращение #{appeal_id} закрыто.

Спасибо за обращение! Если у вас возникнут новые вопросы, не стесняйтесь обращаться."""
                await bot_state.bot.send_message(chat_id=appeal['user_id'], text=user_message)

                # Получаем user_id и username пользователя обращения
                user_id_of_appeal = appeal.get('user_id')
                username = None
                if user_id_of_appeal:
                    try:
                        user_obj = await bot_state.bot.get_chat(user_id_of_appeal)
                        username = user_obj.username
                    except Exception:
                        username = None

                # Обновляем сообщение с обращением
                close_text = f"{callback.message.text}\n\n🔒 Закрыто\n🆔 Telegram ID: {user_id_of_appeal}"
                if username:
                    close_text += f"\n🔗 Username: @{username}"
                await callback.message.edit_text(
                    close_text,
                    reply_markup=None
                )
                await callback.answer("Обращение закрыто")
            else:
                await callback.answer("Не удалось закрыть обращение", show_alert=True)

        except Exception as e:
            error(f"Ошибка при закрытии обращения {appeal_id}: {str(e)}")
            await callback.answer("Произошла ошибка при закрытии обращения", show_alert=True)

    @router.callback_query(F.data.startswith('remove_session:'))
    async def remove_session(callback: types.CallbackQuery) -> None:
        """Обработчик удаления сессии"""
        if not bot_state or not bot_state.db:
            await callback.answer("Ошибка инициализации бота")
            return

        device_id = callback.data.split(':')[1]
        # Показываем подтверждение
        keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(text="Да, удалить", callback_data=f"confirm_remove_session:{device_id}"),
                 types.InlineKeyboardButton(text="Отмена", callback_data="cancel_remove_session")]
            ]
        )
        await callback.message.edit_reply_markup(reply_markup=keyboard)
        await callback.answer("Подтвердите удаление сессии")

    @router.callback_query(F.data.startswith('confirm_remove_session:'))
    async def confirm_remove_session(callback: types.CallbackQuery) -> None:
        if not bot_state or not bot_state.db:
            await callback.answer("Ошибка инициализации бота")
            return

        device_id = callback.data.split(':')[1]
        user_id = callback.from_user.id
        try:
            if await api_remove_session(user_id, device_id):
                await callback.answer("Сессия успешно удалена")
                await callback.message.delete()
            else:
                await callback.answer("Не удалось удалить сессию")
        except Exception as e:
            error(f"Ошибка при удалении сессии {device_id}: {str(e)}")
            await callback.answer("Произошла ошибка при удалении сессии")

    @router.callback_query(F.data == 'cancel_remove_session')
    async def cancel_remove_session(callback: types.CallbackQuery) -> None:
        try:
            user_id = callback.from_user.id  # Используем callback.from_user вместо message
            sessions = await get_user_sessions(str(user_id))

            if not sessions:
                # Если сессий нет, редактируем сообщение с новым текстом и убираем клавиатуру
                await callback.message.edit_text(
                    "У вас нет активных сессий.",
                    reply_markup=None
                )
                await callback.answer()
                return

            # Формируем сообщение
            message_text = "📱 Ваши активные сессии:\n\n"

            # Получаем клавиатуру с сессиями (предполагается, что функция get_sessions_keyboard существует)
            keyboard = get_sessions_keyboard(sessions)

            # Редактируем существующее сообщение (и текст, и клавиатуру)
            await callback.message.edit_text(
                message_text,
                reply_markup=keyboard
            )
            await callback.answer("Удаление отменено")

        except Exception as e:
            error(f"Ошибка при получении списка сессий: {str(e)}")
            # Редактируем сообщение с ошибкой
            await callback.message.edit_text(
                "❌ Произошла ошибка при получении списка сессий",
                reply_markup=None
            )
            await callback.answer()

    @router.callback_query(F.data == 'enable_notifications')
    async def enable_notifications(callback: types.CallbackQuery) -> None:
        """Обработчик включения уведомлений"""
        if not bot_state or not bot_state.db:
            await callback.answer("Ошибка инициализации бота")
            return

        user_id = callback.from_user.id

        try:
            # Проверяем, является ли пользователь админом
            admins = await bot_state.db.get_admins()
            if admins is None:
                admins = []
            admin_ids = {admin['user_id'] for admin in admins}

            if user_id not in admin_ids:
                await callback.answer("У вас нет прав для включения уведомлений")
                return

            # Включаем уведомления
            await bot_state.db.enable_notifications(user_id)
            await callback.answer("Уведомления включены")

        except Exception as e:
            error(f"Ошибка при включении уведомлений для пользователя {user_id}: {str(e)}")
            await callback.answer("Произошла ошибка при включении уведомлений")

    @router.callback_query(F.data == 'disable_notifications')
    async def disable_notifications(callback: types.CallbackQuery) -> None:
        """Обработчик отключения уведомлений"""
        if not bot_state or not bot_state.db:
            await callback.answer("Ошибка инициализации бота")
            return

        user_id = callback.from_user.id

        try:
            # Проверяем, является ли пользователь админом
            admins = await bot_state.db.get_admins()
            if admins is None:
                admins = []
            admin_ids = {admin['user_id'] for admin in admins}

            if user_id not in admin_ids:
                await callback.answer("У вас нет прав для отключения уведомлений")
                return

            # Отключаем уведомления
            await bot_state.db.disable_notifications(user_id)
            await callback.answer("Уведомления отключены")

        except Exception as e:
            error(f"Ошибка при отключении уведомлений для пользователя {user_id}: {str(e)}")
            await callback.answer("Произошла ошибка при отключении уведомлений")

    @router.callback_query(F.data == 'show_sessions')
    async def show_sessions(callback: types.CallbackQuery) -> None:
        """Показывает список сессий пользователя"""
        if not bot_state:
            await callback.answer("Ошибка инициализации бота")
            return

        user_id = callback.from_user.id

        try:
            sessions_dict = await get_user_sessions(str(user_id))

            if not sessions_dict:
                await callback.answer("У вас нет активных сессий")
                return

            # Преобразуем словарь в список сессий для клавиатуры
            sessions_list = [
                {"deviceId": device_id, "deviceType": "UNKNOWN"}
                for device_id in sessions_dict.keys()
            ]

            # Формируем сообщение
            message_text = "📱 Ваши активные сессии:\n\n"
            for device_id in sessions_dict.keys():
                message_text += f"• {device_id[:8]}...\n"

            keyboard = get_sessions_keyboard(sessions_list)

            await callback.message.edit_text(
                message_text,
                reply_markup=keyboard
            )
            await callback.answer()

        except Exception as e:
            error(f"Ошибка при получении списка сессий: {str(e)}")
            await callback.answer("Произошла ошибка при получении списка сессий")
