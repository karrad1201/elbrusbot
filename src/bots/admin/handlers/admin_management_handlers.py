from aiogram import types, Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from src.core.logg_cfg import error
from src.data.keyboards.admin_keyb import *

_admin_bot = None


class AdminManagementStates(StatesGroup):
    """Состояния FSM для управления админами"""
    waiting_for_admin_id = State()
    waiting_for_action = State()
    waiting_for_confirmation = State()
    waiting_for_new_admin_id = State()
    waiting_for_new_admin_name = State()


def setup_admin_management_handlers(router: Router, bot_state) -> None:
    """Настраивает обработчики для управления админами
    
    Args:
        router: Роутер для регистрации обработчиков
        bot_state: Состояние бота
    """
    global _admin_bot
    _admin_bot = bot_state

    @router.callback_query(F.data == 'admin:manage_admins')
    async def show_admin_list(callback: types.CallbackQuery):
        """Показывает список администраторов"""
        if not _admin_bot or not _admin_bot.db:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            # Получаем список всех админов используя существующий метод
            admins = await _admin_bot.db.get_admins(role='all')
            if not admins:
                await callback.message.edit_text(
                    "Список администраторов пуст",
                    reply_markup=manage_admins_keyboard
                )
                return

            # Формируем текст с информацией об админах
            text = "👥 <b>Список администраторов:</b>\n\n"
            for admin in admins:
                # Получаем активное обращение для админа
                active_appeal = await _admin_bot.db.get_active_appeal_by_agent(admin['user_id'])
                appeal_info = f" | Активное обращение: #{active_appeal['id']}" if active_appeal else ""

                text += (
                    f"👤 {admin['name']}\n"
                    f"ID в БД: {admin['id']}\n"
                    f"Telegram ID: {admin['user_id']}\n"
                    f"Должность: {admin['role']}\n"
                    f"{appeal_info}\n\n"
                )

            await callback.message.edit_text(
                text,
                reply_markup=manage_admins_keyboard,
                parse_mode='HTML'
            )

        except Exception as e:
            error(f"Ошибка при получении списка админов: {str(e)}")
            await callback.answer("Произошла ошибка при загрузке списка администраторов", show_alert=True)

    @router.callback_query(F.data == 'admin:add_admin')
    async def start_add_admin(callback: types.CallbackQuery, state: FSMContext):
        """Начинает процесс добавления нового админа"""
        await state.set_state(AdminManagementStates.waiting_for_new_admin_id)
        await callback.message.edit_text(
            "Введите Telegram ID нового администратора:",
            reply_markup=back_to_admin_list_keyboard
        )

    @router.message(AdminManagementStates.waiting_for_new_admin_id)
    async def process_new_admin_id(message: types.Message, state: FSMContext):
        """Обрабатывает ввод ID нового админа"""
        try:
            user_id = int(message.text)
            await state.update_data(new_admin_id=user_id)
            await state.set_state(AdminManagementStates.waiting_for_new_admin_name)
            await message.answer(
                "Введите имя нового администратора:",
                reply_markup=back_to_admin_list_keyboard
            )
        except ValueError:
            await message.answer(
                "Пожалуйста, введите корректный Telegram ID (только цифры)",
                reply_markup=back_to_admin_list_keyboard
            )

    @router.message(AdminManagementStates.waiting_for_new_admin_name)
    async def process_new_admin_name(message: types.Message, state: FSMContext):
        """Обрабатывает ввод имени нового админа"""
        data = await state.get_data()
        user_id = data['new_admin_id']
        name = message.text

        try:
            # Используем существующий метод new_agent
            result = await _admin_bot.db.new_agent(user_id, name)
            if result and result.get('success'):
                # Обновляем кэш админов
                await _admin_bot.global_cache.update_cache()

                # Получаем обновленный список админов
                admins = await _admin_bot.db.get_admins(role='all')
                text = "👥 <b>Список администраторов:</b>\n\n"
                if not admins:
                    text += "Список администраторов пуст"
                else:
                    for admin in admins:
                        active_appeal = await _admin_bot.db.get_active_appeal_by_agent(admin['user_id'])
                        appeal_info = f" | Активное обращение: #{active_appeal['id']}" if active_appeal else ""
                        text += (
                            f"👤 {admin['name']}\n"
                            f"ID в БД: {admin['id']}\n"
                            f"Telegram ID: {admin['user_id']}\n"
                            f"Должность: {admin['role']}\n"
                            f"{appeal_info}\n\n"
                        )

                await message.answer(
                    "✅ Администратор успешно добавлен!\n\n" + text,
                    reply_markup=manage_admins_keyboard,
                    parse_mode='HTML'
                )

            elif result and result.get('error') == "Админ с таким user_id уже существует.":
                await message.answer(
                    "❌ Администратор с таким ID уже существует",
                    reply_markup=back_to_admin_list_keyboard
                )
            else:
                error_message = result.get('error', "Неизвестная ошибка") if result else "Неизвестная ошибка"
                await message.answer(
                    f"❌ Ошибка при добавлении администратора: {error_message}",
                    reply_markup=back_to_admin_list_keyboard
                )
        except Exception as e:
            error(f"Ошибка при добавлении админа: {str(e)}")
            await message.answer(
                "❌ Произошла ошибка при добавлении администратора",
                reply_markup=back_to_admin_list_keyboard
            )
        finally:
            await state.clear()

    @router.callback_query(F.data == 'admin:manage_admin')
    async def start_manage_admin(callback: types.CallbackQuery, state: FSMContext):
        """Начинает процесс управления конкретным админом"""
        await state.set_state(AdminManagementStates.waiting_for_admin_id)
        await callback.message.edit_text(
            "Введите ID администратора из БД для управления:",
            reply_markup=back_to_admin_list_keyboard
        )

    @router.message(AdminManagementStates.waiting_for_admin_id)
    async def process_admin_id(message: types.Message, state: FSMContext):
        """Обрабатывает ввод ID админа для управления"""
        try:
            admin_id = int(message.text)

            # Получаем список всех админов
            admins = await _admin_bot.db.get_admins(role='all')
            admin_info = next((admin for admin in admins if admin['id'] == admin_id), None)

            if not admin_info:
                await message.answer(
                    "❌ Администратор с таким ID не найден",
                    reply_markup=back_to_admin_list_keyboard
                )
                return

            await state.update_data(admin_id=admin_id)
            await state.set_state(AdminManagementStates.waiting_for_action)

            # Создаем клавиатуру с действиями в зависимости от текущей роли
            keyboard_buttons = []

            if admin_info['role'] == 'agent':
                keyboard_buttons = [
                    [InlineKeyboardButton(text="Повысить до техника", callback_data="admin_action:promote")],
                    [InlineKeyboardButton(text="Уволить", callback_data="admin_action:remove")]
                ]
            elif admin_info['role'] == 'tech':
                keyboard_buttons = [
                    [InlineKeyboardButton(text="Повысить до администратора", callback_data="admin_action:promote")],
                    [InlineKeyboardButton(text="Понизить до агента", callback_data="admin_action:demote")],
                    [InlineKeyboardButton(text="Уволить", callback_data="admin_action:remove")]
                ]
            elif admin_info['role'] == 'admin':
                keyboard_buttons = [
                    [InlineKeyboardButton(text="Понизить до техника", callback_data="admin_action:demote")],
                    [InlineKeyboardButton(text="Уволить", callback_data="admin_action:remove")]
                ]

            keyboard_buttons.append([InlineKeyboardButton(text="Назад", callback_data="admin:manage_admins")])
            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

            await message.answer(
                f"Выберите действие для администратора {admin_info['name']} (ID в БД: {admin_id}):",
                reply_markup=keyboard
            )

        except ValueError:
            await message.answer(
                "Пожалуйста, введите корректный ID администратора (только цифры)",
                reply_markup=manage_admins_keyboard
            )

    @router.callback_query(F.data.startswith('admin_action:'))
    async def process_admin_action(callback: types.CallbackQuery, state: FSMContext):
        """Обрабатывает выбор действия для админа"""
        action = callback.data.split(':')[1]
        data = await state.get_data()
        admin_id = data['admin_id']

        # Получаем список всех админов
        admins = await _admin_bot.db.get_admins(role='all')
        admin_info = next((admin for admin in admins if admin['id'] == admin_id), None)

        if not admin_info:
            await callback.answer("Администратор не найден", show_alert=True)
            return

        await state.update_data(action=action)
        await state.set_state(AdminManagementStates.waiting_for_confirmation)

        # Формируем текст подтверждения в зависимости от текущей роли
        action_text = ""
        if action == 'remove':
            action_text = 'уволить'
        elif action == 'promote':
            if admin_info['role'] == 'agent':
                action_text = 'повысить до техника'
            elif admin_info['role'] == 'tech':
                action_text = 'повысить до администратора'
        elif action == 'demote':
            if admin_info['role'] == 'admin':
                action_text = 'понизить до техника'
            elif admin_info['role'] == 'tech':
                action_text = 'понизить до агента'

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="Подтвердить", callback_data="confirm_action:yes"),
                InlineKeyboardButton(text="Отмена", callback_data="confirm_action:no")
            ]
        ])

        await callback.message.edit_text(
            f"Вы уверены, что хотите {action_text} администратора {admin_info['name']} (ID в БД: {admin_id})?",
            reply_markup=keyboard
        )

    @router.callback_query(F.data.startswith('confirm_action:'))
    async def process_confirmation(callback: types.CallbackQuery, state: FSMContext):
        """Обрабатывает подтверждение действия"""
        if callback.data == 'confirm_action:no':
            await state.clear()
            await show_admin_list(callback)
            return

        data = await state.get_data()
        admin_id = data['admin_id']
        action = data['action']

        try:
            # Получаем список всех админов
            admins = await _admin_bot.db.get_admins(role='all')
            admin_info = next((admin for admin in admins if admin['id'] == admin_id), None)

            if not admin_info:
                await callback.answer("Администратор не найден", show_alert=True)
                return

            success = False
            if action == 'remove':
                # Используем curate_admin с ролью 'ban' для удаления
                success = await _admin_bot.db.curate_admin(admin_id, 'ban')
            elif action == 'promote':
                if admin_info['role'] == 'agent':
                    success = await _admin_bot.db.curate_admin(admin_id, 'tech')
                elif admin_info['role'] == 'tech':
                    success = await _admin_bot.db.curate_admin(admin_id, 'admin')
            elif action == 'demote':
                if admin_info['role'] == 'admin':
                    success = await _admin_bot.db.curate_admin(admin_id, 'tech')
                elif admin_info['role'] == 'tech':
                    success = await _admin_bot.db.curate_admin(admin_id, 'agent')

            if success:
                await _admin_bot.global_cache.update_cache()
                await callback.answer("Действие успешно выполнено!", show_alert=True)
                await show_admin_list(callback)
            else:
                await callback.answer("Ошибка при выполнении действия", show_alert=True)

        except Exception as e:
            error(f"Ошибка при выполнении действия с админом: {str(e)}")
            await callback.message.edit_text(
                "❌ Произошла ошибка при выполнении действия",
                reply_markup=manage_admins_keyboard
            )
        finally:
            await state.clear()

    @router.callback_query(F.data == 'back_to_admin_list')
    async def back_to_admin_list(callback: types.CallbackQuery, state: FSMContext):
        """Возвращает в список администраторов"""
        await state.clear()
        # Получаем список всех админов
        admins = await _admin_bot.db.get_admins(role='all')
        text = "👥 <b>Список администраторов:</b>\n\n"
        if not admins:
            text += "Список администраторов пуст"
        else:
            for admin in admins:
                active_appeal = await _admin_bot.db.get_active_appeal_by_agent(admin['user_id'])
                appeal_info = f" | Активное обращение: #{active_appeal['id']}" if active_appeal else ""
                text += (
                    f"👤 {admin['name']}\n"
                    f"ID в БД: {admin['id']}\n"
                    f"Telegram ID: {admin['user_id']}\n"
                    f"Должность: {admin['role']}\n"
                    f"{appeal_info}\n\n"
                )

        await callback.message.edit_text(
            text,
            reply_markup=manage_admins_keyboard,
            parse_mode='HTML'
        )

    @router.callback_query(F.data == 'admin:back')
    async def back_to_main_menu(callback: types.CallbackQuery, state: FSMContext):
        """Возвращает в главное меню администратора"""
        await state.clear()
        admin_data = await _admin_bot.db.get_admin_by_user_id(callback.from_user.id)
        if admin_data:
            await callback.message.edit_text(
                get_admin_info_text(admin_data),
                reply_markup=get_admin_panel_keyboard(admin_data),
                parse_mode='HTML'
            )
        else:
            await callback.answer("Ошибка: Не удалось получить данные администратора.", show_alert=True)
