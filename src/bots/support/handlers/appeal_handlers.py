import asyncio
import time

from aiogram import types, Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from src.bots.support.facts import get_fact
from src.bots.support.utils import delete_message_later
from src.core.logg_cfg import info, error


class Form(StatesGroup):
    """Состояния для FSM"""
    theme = State()
    name = State()
    description = State()

async def setup_appeal_handlers(router: Router, bot_state) -> None:
    """Настраивает обработчики обращений"""
    
    @router.callback_query(F.data == 'make_appeal')
    async def make_appeal(callback: types.CallbackQuery, state: FSMContext) -> None:
        if not bot_state:
            msg = await callback.message.answer("Ошибка инициализации бота")
            asyncio.create_task(delete_message_later(msg))
            await callback.answer()
            return

        user_id = callback.from_user.id

        # Проверяем, не является ли пользователь админом
        admins = await bot_state.db.get_admins()
        if admins is None:
            admins = []
        admin_info = {admin['user_id']: admin['role'] for admin in admins}
        if user_id in admin_info:
            msg = await callback.message.answer("Администраторы не могут создавать обращения")
            asyncio.create_task(delete_message_later(msg))
            await callback.answer()
            return

        # Проверяем наличие активных обращений
        active_appeals = await bot_state.db.get_user_active_appeals(user_id)
        if active_appeals:
            msg = await callback.message.answer(
                "У вас уже есть активное обращение. Завершите его перед созданием нового.")
            task = asyncio.create_task(delete_message_later(msg))
            await task
            await callback.answer()
            return

        # Проверяем кулдаун
        if not await bot_state.can_create_appeal(user_id):
            remaining_time = int(bot_state.APPEAL_COOLDOWN - (time.time() - bot_state.user_appeal_cooldown[user_id]))
            await callback.answer(f"Подождите {remaining_time} секунд перед созданием нового обращения",
                                  show_alert=True)
            return

        await state.set_state(Form.theme)

        try:
            await callback.message.delete()
            await callback.message.answer(
                '🔖 Выберите категорию вашей проблемы:',
                reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Проблемы с авторизацией", callback_data="theme:auth")],
                        [types.InlineKeyboardButton(text="Оплата", callback_data="theme:payment")],
                        [types.InlineKeyboardButton(text="Подключение", callback_data="theme:connection")],
                        [types.InlineKeyboardButton(text="Другое", callback_data="theme:other")]
                    ]
                )
            )
        except Exception as e:
            error(f"Не удалось удалить предыдущее сообщение: {str(e)}")
            await callback.message.answer(
                '🔖 Выберите категорию вашей проблемы:',
                reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Проблемы с авторизацией", callback_data="theme:auth")],
                        [types.InlineKeyboardButton(text="Оплата", callback_data="theme:payment")],
                        [types.InlineKeyboardButton(text="Подключение", callback_data="theme:connection")],
                        [types.InlineKeyboardButton(text="Другое", callback_data="theme:other")]
                    ]
                )
            )

        await callback.answer()

    @router.callback_query(F.data.startswith('theme:'))
    async def theme_choose(callback: types.CallbackQuery, state: FSMContext) -> None:
        if not bot_state:
            msg = await callback.message.answer("Ошибка инициализации бота")
            asyncio.create_task(delete_message_later(msg))
            await callback.answer()
            return

        user_id = callback.from_user.id

        # Проверяем, не является ли пользователь админом
        admins = await bot_state.db.get_admins()
        if admins is None:
            admins = []
        admin_info = {admin['user_id']: admin['role'] for admin in admins}
        if user_id in admin_info:
            msg = await callback.message.answer("Администраторы не могут создавать обращения")
            asyncio.create_task(delete_message_later(msg))
            await callback.answer()
            return

        # Проверяем наличие активных обращений
        active_appeals = await bot_state.db.get_user_active_appeals(user_id)
        if active_appeals:
            await callback.answer("У вас уже есть активное обращение. Завершите его перед созданием нового.",
                                  show_alert=True)
            await state.clear()
            return

        theme = callback.data.split(':')[1]
        theme_display = bot_state.theme_names.get(theme, theme)

        await state.update_data(theme=theme)
        await callback.message.edit_text(
            f"Вы выбрали категорию: {theme_display}\n\nКак к вам обращаться?",
            reply_markup=None
        )
        await state.set_state(Form.name)
        await callback.answer()

    @router.message(Form.name)
    async def get_name(message: types.Message, state: FSMContext) -> None:
        if not bot_state:
            await message.answer("Ошибка инициализации бота")
            await state.clear()
            return

        user_id = message.from_user.id

        # Проверяем, не является ли пользователь админом
        admins = await bot_state.db.get_admins()
        if admins is None:
            admins = []
        admin_info = {admin['user_id']: admin['role'] for admin in admins}
        if user_id in admin_info:
            await message.answer("Администраторы не могут создавать обращения")
            await state.clear()
            return

        # Проверяем наличие активных обращений
        active_appeals = await bot_state.db.get_user_active_appeals(user_id)
        if active_appeals:
            await message.answer("У вас уже есть активное обращение. Завершите его перед созданием нового.")
            await state.clear()
            return

        # Валидация имени
        name = message.text.strip()
        if not name:
            await message.answer("Имя не может быть пустым")
            return

        if len(name) > 100:
            await message.answer("Имя слишком длинное. Максимальная длина - 100 символов")
            return

        if not all(c.isprintable() for c in name):
            await message.answer("Имя содержит недопустимые символы")
            return

        await state.update_data(name=name)
        await message.answer(
            "Почти готово! Вам осталось описать свою проблему, и вскоре наши специалисты свяжутся с вами для её решения.\n\n"
            "Опишите свою проблему.",
            reply_markup=None
        )
        await state.set_state(Form.description)

    @router.message(Form.description)
    async def get_description(message: types.Message, state: FSMContext) -> None:
        if not bot_state:
            await message.answer("Ошибка инициализации бота")
            await state.clear()
            return

        user_id = message.from_user.id

        # Проверяем, не является ли пользователь админом
        admins = await bot_state.db.get_admins()
        if admins is None:
            admins = []
        admin_info = {admin['user_id']: admin['role'] for admin in admins}
        if user_id in admin_info:
            await message.answer("Администраторы не могут создавать обращения")
            await state.clear()
            return

        # Проверяем наличие активных обращений
        active_appeals = await bot_state.db.get_user_active_appeals(user_id)
        if active_appeals:
            await message.answer("У вас уже есть активное обращение. Завершите его перед созданием нового.")
            await state.clear()
            return

        if await bot_state.is_banned(user_id):
            await message.answer("Вы заблокированы и не можете создавать обращения")
            await state.clear()
            return

        # Валидация описания
        description = message.text.strip()
        if not description:
            await message.answer("Описание не может быть пустым")
            return

        if len(description) > 4000:
            await message.answer("Описание слишком длинное. Максимальная длина - 4000 символов")
            return

        if not all(c.isprintable() for c in description):
            await message.answer("Описание содержит недопустимые символы")
            return

        # Получаем текущие данные состояния
        data = await state.get_data()

        # Проверяем, не было ли уже создано обращение с этими данными
        if 'appeal_created' in data:
            await message.answer("Ваше обращение уже создано. Пожалуйста, дождитесь ответа агента.")
            await state.clear()
            return

        await state.update_data(description=description)
        data = await state.get_data()
        theme = data.get('theme')
        name = data.get('name')
        description = data.get('description')

        if not bot_state.db:
            await message.answer("Ошибка подключения к базе данных")
            await state.clear()
            return

        # Финальная проверка на активные обращения перед созданием
        active_appeals = await bot_state.db.get_user_active_appeals(user_id)
        if active_appeals:
            await message.answer("У вас уже есть активное обращение. Завершите его перед созданием нового.")
            await state.clear()
            return

        try:
            response = await bot_state.db.add_appeals(theme=theme, name=name, description=description, user_id=user_id)
            fact = get_fact()
            if 'id' in response:
                # Помечаем, что обращение создано
                await state.update_data(appeal_created=True)
                await notification_agents(
                    bot_state=bot_state,
                    appeal_id=response['id'],
                    theme=theme,
                    name=name,
                    description=description
                )
                await message.answer(f"""👨‍💻 Ваше обращение было создано. Пару секунд, а иногда минут и ваш персональный агент будет на связи.

А вот вам интересный факт: 

{fact}

Скорее всего после прочтения факта вам уже ответят!""")
                await message.answer_sticker("CAACAgIAAxkBAAEOokBoP6aLwnOh77vO5PIidNctqyimCQACSAIAAladvQoc9XL43CkU0DYE")
            else:
                await message.answer('Ошибка при создании обращения, попробуйте позже')
        except Exception as e:
            error(f"Ошибка при создании обращения: {str(e)}")
            await message.answer("Произошла ошибка при создании обращения. Пожалуйста, попробуйте позже.")

        await state.clear()

async def notification_agents(bot_state, appeal_id: int, theme: str, name: str, description: str) -> None:
    """Отправляет уведомления агентам о новом обращении"""
    if not bot_state or not bot_state.db:
        error("Bot state or database not initialized")
        return

    try:
        # Получаем всех админов с включенными уведомлениями
        admins = await bot_state.db.get_admins()
        if admins is None:
            admins = []
        active_admins = [admin for admin in admins if await bot_state.is_notification_enabled(admin['user_id'])]

        if not active_admins:
            info("Нет активных админов для отправки уведомлений")
            return

        # Получаем данные пользователя
        user = None
        try:
            user = await bot_state.bot.get_chat(appeal_id)  # appeal_id не user_id, исправим ниже
        except Exception:
            user = None

        # Получаем user_id и username через БД обращения
        appeal = await bot_state.db.get_appeal(appeal_id)
        user_id = appeal.get('user_id')
        username = None
        if user_id:
            try:
                user_obj = await bot_state.bot.get_chat(user_id)
                username = user_obj.username
            except Exception:
                username = None

        # Используем словарь из состояния бота для человекочитаемого названия категории
        theme_display = bot_state.theme_names.get(theme, theme)

        # Формируем текст сообщения
        message_text = f"""🆕 Новое обращение #{appeal_id}

👤 От: {name}
🆔 Telegram ID: {user_id}
"""
        if username:
            message_text += f"🔗 Username: @{username}\n"
        message_text += f"📝 Тема: {theme_display}\n\n📋 Описание проблемы:\n{description}\n\nНажмите кнопку ниже, чтобы принять обращение."

        # Создаем клавиатуру для принятия обращения
        keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(
                    text='Принять обращение',
                    callback_data=f'accept_appeal:{appeal_id}'
                )]
            ]
        )

        # Отправляем уведомление каждому активному админу
        for admin in active_admins:
            try:
                sent_message = await bot_state.bot.send_message(
                    chat_id=admin['user_id'],
                    text=message_text,
                    reply_markup=keyboard
                )

                # Сохраняем сообщение в базе данных как уведомление
                await bot_state.db.add_message(
                    appeal_id=appeal_id,
                    user_id=admin['user_id'],
                    message_id=sent_message.message_id,
                    text=f"Новое обращение #{appeal_id}",  # Сохраняем краткий текст для логов/БД
                    is_notification=True
                )

                info(f"Отправлено уведомление о обращении #{appeal_id} агенту {admin['user_id']}")

            except Exception as e:
                error(f"Ошибка при отправке уведомления агенту {admin['user_id']}: {str(e)}")

    except Exception as e:
        error(f"Ошибка при отправке уведомлений агентам: {str(e)}") 