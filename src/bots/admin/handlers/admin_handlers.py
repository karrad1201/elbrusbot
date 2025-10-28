from aiogram import types, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import asyncio

from src.core.logg_cfg import error, debug, info
from src.data.keyboards.admin_keyb import *
from src.bots.support.handlers.auth_handlers import API_BASE_URL, get_session

_admin_bot = None

class BroadcastStates(StatesGroup):
    """Состояния FSM для рассылки"""
    waiting_for_message = State()

def setup_handlers(router: Router, bot_state) -> None:
    """Настраивает обработчики команд для админ бота
    
    Args:
        router: Роутер для регистрации обработчиков
        bot_state: Состояние бота
    """
    global _admin_bot
    _admin_bot = bot_state

    @router.message(Command("start"))
    async def cmd_start(message: types.Message):
        global _admin_bot
        if not _admin_bot:
            await message.answer("Ошибка инициализации бота")
            return

        user_id = message.from_user.id

        # Проверяем, является ли пользователь админом
        if not await _admin_bot.is_admin(user_id):
            await message.answer("У вас нет доступа к админ-панели")
            return

        try:
            # Получаем информацию об админе
            admin_info = await _admin_bot.db.get_admin_by_user_id(user_id)
            if not admin_info:
                await message.answer("Ошибка получения данных администратора")
                return

            # Добавляем отладочную информацию
            debug(f"Получены данные админа: {admin_info}")
            debug(f"Роль админа: {admin_info.get('role')} (тип: {type(admin_info.get('role'))})")

            # Формируем текст с информацией об админе
            info_text = get_admin_info_text(admin_info)

            # Получаем клавиатуру в зависимости от роли
            keyboard = get_admin_panel_keyboard(admin_info)

            await message.answer(
                info_text,
                reply_markup=keyboard,
                parse_mode='HTML'
            )

        except Exception as e:
            error(f"Ошибка при обработке команды /start: {str(e)}")
            await message.answer("Произошла ошибка при загрузке админ-панели")

    @router.callback_query(F.data == 'admin:settings')
    async def show_settings(callback: types.CallbackQuery):
        if not _admin_bot or not _admin_bot.db:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        admin_info = await _admin_bot.db.get_admin_by_user_id(callback.from_user.id)
        if not admin_info:
            await callback.answer("Ошибка получения данных администратора", show_alert=True)
            return

        await callback.message.edit_text(
            "⚙️ <b>Настройки</b>\n\n"
            "Здесь вы можете настроить параметры работы с ботом.",
            reply_markup=settings_keyboard,
            parse_mode='HTML'
        )

    @router.callback_query(F.data == 'settings:notifications')
    async def show_notification_settings(callback: types.CallbackQuery):
        if not _admin_bot or not _admin_bot.db:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        admin_info = await _admin_bot.db.get_admin_by_user_id(callback.from_user.id)
        if not admin_info:
            await callback.answer("Ошибка получения данных администратора", show_alert=True)
            return

        await callback.message.edit_text(
            f"🔔 <b>Настройки уведомлений</b>\n\n"
            f"Текущий статус: {'включены' if admin_info.get('show_appeals', True) else 'отключены'}\n"
            f"Выберите действие:",
            reply_markup=notification_settings_keyboard,
            parse_mode='HTML'
        )

    @router.callback_query(F.data.startswith('settings:notifications:'))
    async def toggle_notifications(callback: types.CallbackQuery):
        if not _admin_bot or not _admin_bot.db:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        action = callback.data.split(':')[-1]
        new_status = action == 'on'

        admin_info = await _admin_bot.db.get_admin_by_user_id(callback.from_user.id)
        if not admin_info:
            await callback.answer("Ошибка получения данных администратора", show_alert=True)
            return

        success = await _admin_bot.db.update_admin_settings(admin_info['id'], show_appeals=new_status)
        if success:
            # Обновляем кэш после изменения настроек
            await _admin_bot.global_cache.update_cache()
            status_text = "включены" if new_status else "отключены"
            await callback.answer(f"Уведомления {status_text}", show_alert=True)
            await show_notification_settings(callback)
        else:
            await callback.answer("Ошибка при обновлении настроек", show_alert=True)

    @router.callback_query(F.data == 'admin:active_appeals')
    async def show_active_appeals(callback: types.CallbackQuery):
        if not _admin_bot or not _admin_bot.db:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        appeals = await _admin_bot.db.get_open_appeals()
        if not appeals:
            await callback.message.answer("Нет открытых обращений.")
            await callback.answer()
            return

        text = "🟢 <b>Список открытых обращений:</b>\n\n"
        for appeal in appeals:
            text += (
                f"#{appeal['id']} | {appeal.get('theme', '-')}\n"
                f"От: {appeal.get('name', 'Аноним')} | "
                f"Описание: {appeal['description']}\n"
                f"Создано: {appeal['created_at']}\n\n"
            )
        await callback.message.answer(text, parse_mode='HTML')
        await callback.answer()

    @router.callback_query(F.data == 'admin:recent_appeals')
    async def show_appeals_history(callback: types.CallbackQuery):
        if not _admin_bot or not _admin_bot.db:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        appeals = await _admin_bot.db.get_closed_appeals()
        if not appeals:
            await callback.message.answer("Нет закрытых обращений.")
            await callback.answer()
            return

        text = "📜 <b>История обращений:</b>\n\n"
        for appeal in appeals:
            text += (
                f"#{appeal['id']} | {appeal.get('theme', '-')}\n"
                f"От: {appeal.get('name', 'Аноним')} | "
                f"Описание: {appeal['description']}\n"
                f"Создано: {appeal['created_at']}\n"
                f"Статус: {appeal['status']}\n\n"
            )
        await callback.message.answer(text, parse_mode='HTML')
        await callback.answer()

    @router.callback_query(F.data == 'admin:broadcast')
    async def show_broadcast_menu(callback: types.CallbackQuery):
        """Показывает меню рассылки"""
        if not _admin_bot or not _admin_bot.db:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        admin_info = await _admin_bot.db.get_admin_by_user_id(callback.from_user.id)
        if not admin_info:
            await callback.answer("Ошибка получения данных администратора", show_alert=True)
            return

        await callback.message.edit_text(
            "📨 <b>Меню рассылки</b>\n\n"
            "Выберите действие:",
            reply_markup=broadcast_keyboard,
            parse_mode='HTML'
        )

    @router.callback_query(F.data == 'broadcast:new')
    async def start_broadcast(callback: types.CallbackQuery, state: FSMContext):
        """Начинает процесс создания новой рассылки"""
        if not _admin_bot or not _admin_bot.db:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        admin_info = await _admin_bot.db.get_admin_by_user_id(callback.from_user.id)
        if not admin_info:
            await callback.answer("Ошибка получения данных администратора", show_alert=True)
            return

        await state.set_state(BroadcastStates.waiting_for_message)
        await callback.message.edit_text(
            "📝 Введите текст сообщения для рассылки:\n\n"
            "Поддерживается HTML-форматирование.",
            reply_markup=back_to_admin_list_keyboard,
            parse_mode='HTML'
        )

    @router.message(BroadcastStates.waiting_for_message)
    async def process_broadcast_message(message: types.Message, state: FSMContext):
        """Обрабатывает сообщение для рассылки с исправленными проверками"""
        if not _admin_bot or not _admin_bot.db:
            await message.answer("Ошибка инициализации бота")
            return

        try:
            # Получаем список пользователей через API
            session = await get_session()
            async with session.get(f"{API_BASE_URL}/api/auth/users") as response:
                if response.status != 200:
                    await message.answer("❌ Ошибка получения списка пользователей")
                    return

                users = await response.json()
                if not users:
                    await message.answer("❌ Список пользователей пуст")
                    return

                # Отправляем сообщение каждому пользователю
                success_count = 0
                fail_count = 0
                total = len(users)

                await message.answer(f"📨 Начинаю рассылку сообщения для {total} пользователей...")

                for user in users:
                    try:
                        # Исправлено: используем правильное поле telegramId вместо tetegramId
                        user_id = user.get('telegramId')
                        if not user_id:
                            error(f"Пользователь без telegramId: {user}")
                            fail_count += 1
                            continue

                        # Проверяем, что user_id - строка, содержащая только цифры
                        if not isinstance(user_id, str) or not user_id.isdigit():
                            error(f"Некорректный telegramId: {user_id}")
                            fail_count += 1
                            continue

                        # Преобразуем в int для отправки
                        chat_id = int(user_id)
                        from src.core.server.serverlifespan import bot
                        await bot.send_message(
                            chat_id=chat_id,
                            text=message.text,
                            parse_mode='HTML'
                        )
                        success_count += 1
                        await asyncio.sleep(0.05)  # Небольшая задержка между отправками

                    except Exception as e:
                        error(f"Ошибка при отправке сообщения пользователю {user_id}: {str(e)}")
                        fail_count += 1

                # Отправляем статистику рассылки
                stats_text = (
                    f"📊 <b>Статистика рассылки:</b>\n\n"
                    f"✅ Успешно отправлено: {success_count}\n"
                    f"❌ Ошибок отправки: {fail_count}\n"
                    f"📝 Всего получателей: {total}"
                )

                await message.answer(stats_text, parse_mode='HTML')

        except Exception as e:
            error(f"Ошибка при выполнении рассылки: {str(e)}")
            await message.answer("❌ Произошла ошибка при выполнении рассылки")

        finally:
            await state.clear()
