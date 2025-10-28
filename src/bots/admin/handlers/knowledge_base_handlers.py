import json
from pathlib import Path
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.core.logg_cfg import error
from src.data.keyboards.admin_keyb import *

_admin_bot = None

# Путь к файлу базы знаний (относительно корня проекта)
KNOWLEDGE_BASE_JSON = Path("src/data/knowledge_base.json")

# Создаем папку, если ее нет
KNOWLEDGE_BASE_JSON.parent.mkdir(parents=True, exist_ok=True)


class KnowledgeBaseStates(StatesGroup):
    waiting_for_title = State()
    waiting_for_link = State()
    waiting_for_edit_title = State()
    waiting_for_edit_link = State()


async def save_knowledge_base(articles: list):
    """Сохраняет базу знаний в JSON файл и обновляет кэш"""
    try:
        with open(KNOWLEDGE_BASE_JSON, 'w', encoding='utf-8') as f:
            json.dump(articles, f, ensure_ascii=False, indent=2)
        # Обновляем кэш после сохранения
        if _admin_bot and hasattr(_admin_bot.cache, '_knowledge_base'):
            _admin_bot.cache._knowledge_base = articles
    except Exception as e:
        error(f"Ошибка сохранения базы знаний: {str(e)}")


async def load_knowledge_base() -> list:
    """Загружает базу знаний из JSON файла и обновляет кэш"""
    try:
        if KNOWLEDGE_BASE_JSON.exists():
            with open(KNOWLEDGE_BASE_JSON, 'r', encoding='utf-8') as f:
                articles = json.load(f)
                # Обновляем кэш после загрузки
                if _admin_bot and hasattr(_admin_bot.cache, '_knowledge_base'):
                    _admin_bot.cache._knowledge_base = articles
                return articles
    except Exception as e:
        error(f"Ошибка загрузки базы знаний: {str(e)}")
    return []


def setup_knowledge_base_handlers(router: Router, bot_state) -> None:
    """Настраивает обработчики для базы знаний"""
    global _admin_bot
    _admin_bot = bot_state
    import asyncio
    # Инициализация базы знаний при старте
    if not KNOWLEDGE_BASE_JSON.exists():
        default_articles = [{
            "title": "Как подключить VPN",
            "link": "https://example.com/vpn-setup"
        }]
        asyncio.create_task(save_knowledge_base(default_articles))

    @router.callback_query(F.data == 'admin:knowledge_base')
    async def show_knowledge_base(callback: CallbackQuery):
        """Показывает базу знаний"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            user_id = callback.from_user.id
            if not await _admin_bot.is_admin(user_id):
                await callback.answer("У вас нет доступа к базе знаний", show_alert=True)
                return

            admin_info = await _admin_bot.db.get_admin_by_user_id(user_id)
            if not admin_info:
                await callback.answer("Ошибка получения данных администратора", show_alert=True)
                return

            admin_role = admin_info.get('role')
            articles = await load_knowledge_base()  # Загружаем из JSON

            text = "📚 База знаний:\n\n"
            if not articles:
                text += "База знаний пуста"
            else:
                for article in articles:
                    text += f"<b><a href='{article['link']}'>{article['title']}</a></b>\n\n"

            keyboard_buttons = []
            if admin_role in ['tech', 'admin']:
                keyboard_buttons.append([InlineKeyboardButton(text='📝 Добавить статью', callback_data='kb:add')])
                keyboard_buttons.append([InlineKeyboardButton(text='✏️ Редактировать', callback_data='kb:edit')])

            keyboard_buttons.append([InlineKeyboardButton(text='◀️ Назад', callback_data='admin:back')])
            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

            await callback.message.edit_text(
                text,
                reply_markup=keyboard,
                parse_mode="HTML"
            )

        except Exception as e:
            error(f"Ошибка при отображении базы знаний: {str(e)}")
            await callback.answer("Произошла ошибка при загрузке базы знаний", show_alert=True)

    @router.callback_query(F.data == 'kb:add')
    async def add_knowledge_start(callback: CallbackQuery, state: FSMContext):
        """Начинает процесс добавления статьи"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            if not await _admin_bot.is_admin(callback.from_user.id):
                await callback.answer("У вас нет доступа к управлению базой знаний", show_alert=True)
                return

            await state.set_state(KnowledgeBaseStates.waiting_for_title)
            await callback.message.edit_text(
                "Введите название статьи:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Отмена", callback_data="admin:knowledge_base")]]
                )
            )

        except Exception as e:
            error(f"Ошибка при начале добавления статьи: {str(e)}")
            await callback.answer("Произошла ошибка", show_alert=True)

    @router.message(KnowledgeBaseStates.waiting_for_title)
    async def process_title(message: Message, state: FSMContext):
        """Обрабатывает ввод названия статьи"""
        if not _admin_bot:
            await message.answer("Ошибка инициализации бота")
            return

        try:
            if not await _admin_bot.is_admin(message.from_user.id):
                await message.answer("У вас нет доступа к управлению базой знаний")
                return

            await state.update_data(title=message.text)
            await state.set_state(KnowledgeBaseStates.waiting_for_link)
            await message.answer(
                "Теперь введите ссылку:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Отмена", callback_data="admin:knowledge_base")]]
                )
            )

        except Exception as e:
            error(f"Ошибка при обработке названия статьи: {str(e)}")
            await message.answer("Произошла ошибка")

    @router.message(KnowledgeBaseStates.waiting_for_link)
    async def process_link(message: Message, state: FSMContext):
        """Обрабатывает ввод ссылки"""
        if not _admin_bot:
            await message.answer("Ошибка инициализации бота")
            return

        try:
            if not await _admin_bot.is_admin(message.from_user.id):
                await message.answer("У вас нет доступа к управлению базой знаний")
                return

            data = await state.get_data()
            articles = await load_knowledge_base()

            # Проверка на уникальность ссылки
            if any(a['link'] == message.text for a in articles):
                await message.answer("Статья с такой ссылкой уже существует!")
                return

            articles.append({
                "title": data["title"],
                "link": message.text
            })
            await save_knowledge_base(articles)

            await message.answer(
                "✅ Статья успешно добавлена в базу знаний!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Вернуться к базе знаний", callback_data="admin:knowledge_base")]
                ])
            )
            await state.clear()

        except Exception as e:
            error(f"Ошибка при обработке ссылки: {str(e)}")
            await message.answer("Произошла ошибка при добавлении статьи")

    @router.callback_query(F.data == 'kb:remove')
    async def remove_knowledge(callback: CallbackQuery):
        """Показывает список статей для удаления"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            if not await _admin_bot.is_admin(callback.from_user.id):
                await callback.answer("У вас нет доступа к управлению базой знаний", show_alert=True)
                return

            # Используем load_knowledge_base() вместо обращения к кэшу напрямую
            articles = await load_knowledge_base()

            if not articles:
                await callback.message.edit_text(
                    "База знаний пуста",
                    reply_markup=knowledge_base_keyboard
                )
                return

            builder = InlineKeyboardBuilder()
            for article in articles:
                builder.add(InlineKeyboardButton(
                    text=f"Удалить: {article['title']}",
                    callback_data=f"kb:remove_{article['link']}"
                ))
            builder.add(InlineKeyboardButton(
                text="◀️ Назад",
                callback_data="admin:knowledge_base"
            ))

            await callback.message.edit_text(
                "Выберите статью для удаления:",
                reply_markup=builder.as_markup()
            )

        except Exception as e:
            error(f"Ошибка при отображении списка статей для удаления: {str(e)}")
            await callback.answer("Произошла ошибка", show_alert=True)

    @router.callback_query(F.data.startswith("kb:remove_"))
    async def process_remove_knowledge(callback: CallbackQuery):
        """Обрабатывает удаление статьи"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            if not await _admin_bot.is_admin(callback.from_user.id):
                await callback.answer("У вас нет доступа к управлению базой знаний", show_alert=True)
                return

            link = callback.data.replace("kb:remove_", "")
            articles = await load_knowledge_base()

            # Удаляем статью
            articles = [a for a in articles if a['link'] != link]
            await save_knowledge_base(articles)

            await callback.message.edit_text(
                "✅ Статья успешно удалена!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Вернуться к базе знаний", callback_data="admin:knowledge_base")]
                ])
            )

        except Exception as e:
            error(f"Ошибка при удалении статьи: {str(e)}")
            await callback.answer("Произошла ошибка при удалении статьи", show_alert=True)

    @router.callback_query(F.data == 'kb:edit')
    async def edit_knowledge_start(callback: CallbackQuery):
        """Начинает процесс редактирования статьи"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            if not await _admin_bot.is_admin(callback.from_user.id):
                await callback.answer("У вас нет доступа к управлению базой знаний", show_alert=True)
                return

            # Используем load_knowledge_base() вместо обращения к кэшу напрямую
            articles = await load_knowledge_base()

            if not articles:
                await callback.message.edit_text(
                    "База знаний пуста",
                    reply_markup=knowledge_base_keyboard
                )
                return

            builder = InlineKeyboardBuilder()
            for article in articles:
                builder.add(InlineKeyboardButton(
                    text=f"✏️ {article['title']}",
                    callback_data=f"kb:edit_article_{articles.index(article)}"
                ))
            builder.add(InlineKeyboardButton(
                text="◀️ Назад",
                callback_data="admin:knowledge_base"
            ))

            await callback.message.edit_text(
                "Выберите статью для редактирования:",
                reply_markup=builder.as_markup()
            )

        except Exception as e:
            error(f"Ошибка при отображении списка статей для редактирования: {str(e)}")
            await callback.answer("Произошла ошибка", show_alert=True)

    @router.callback_query(F.data.startswith("kb:edit_article_"))
    async def edit_knowledge_article(callback: CallbackQuery, state: FSMContext):
        """Начинает редактирование выбранной статьи"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            user_id = callback.from_user.id

            # Проверяем, является ли пользователь админом
            if not await _admin_bot.is_admin(user_id):
                await callback.answer("У вас нет доступа к управлению базой знаний", show_alert=True)
                return

            # Получаем информацию об админе для определения роли
            admin_info = await _admin_bot.db.get_admin_by_user_id(user_id)
            if not admin_info:
                await callback.answer("Ошибка получения данных администратора", show_alert=True)
                return

            admin_role = admin_info.get('role')

            # Получаем индекс статьи из callback_data
            article_index = int(callback.data.replace("kb:edit_article_", ""))
            articles = await _admin_bot.cache.get_knowledge_base()

            if article_index < 0 or article_index >= len(articles):
                await callback.answer("Статья не найдена", show_alert=True)
                return

            article = articles[article_index]
            await state.update_data(edit_link=article['link'])

            # Создаем клавиатуру с опциями редактирования в зависимости от роли
            keyboard_buttons = []

            if admin_role in ['tech', 'admin']:
                keyboard_buttons.append(
                    [InlineKeyboardButton(text="✏️ Изменить название", callback_data=f"kb:edit_title_{article_index}")])
                keyboard_buttons.append(
                    [InlineKeyboardButton(text="🔗 Изменить ссылку", callback_data=f"kb:edit_link_{article_index}")])
                keyboard_buttons.append(
                    [InlineKeyboardButton(text="❌ Удалить статью", callback_data=f"kb:delete_{article_index}")])

            keyboard_buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin:knowledge_base")])

            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

            await callback.message.edit_text(
                f"<b>Редактирование статьи:</b>\n\n"
                f"📝 Название: {article['title']}\n"
                f"🔗 Ссылка: {article['link']}\n\n"
                f"Выберите действие:",
                reply_markup=keyboard,
                parse_mode="HTML"
            )

        except Exception as e:
            error(f"Ошибка при начале редактирования статьи: {str(e)}")
            await callback.answer("Произошла ошибка", show_alert=True)

    @router.callback_query(F.data.startswith("kb:edit_title_"))
    async def edit_title_start(callback: CallbackQuery, state: FSMContext):
        """Начинает редактирование названия статьи"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            # Получаем индекс статьи из callback_data
            callback_data = callback.data.replace("kb:edit_title_", "")
            article_index = int(callback_data)
            articles = await _admin_bot.cache.get_knowledge_base()

            if article_index < 0 or article_index >= len(articles):
                await callback.answer("Статья не найдена", show_alert=True)
                return

            article = articles[article_index]
            await state.update_data(edit_link=article['link'])
            await state.set_state(KnowledgeBaseStates.waiting_for_edit_title)

            await callback.message.edit_text(
                f"Текущее название: {article['title']}\nВведите новое название:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"kb:edit_article_{article_index}")]
                ])
            )

        except Exception as e:
            error(f"Ошибка при начале редактирования названия: {str(e)}")
            await callback.answer("Произошла ошибка", show_alert=True)

    @router.callback_query(F.data.startswith("kb:edit_link_"))
    async def edit_link_start(callback: CallbackQuery, state: FSMContext):
        """Начинает редактирование ссылки статьи"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            # Получаем индекс статьи из callback_data
            callback_data = callback.data.replace("kb:edit_link_", "")
            article_index = int(callback_data)
            articles = await _admin_bot.cache.get_knowledge_base()

            if article_index < 0 or article_index >= len(articles):
                await callback.answer("Статья не найдена", show_alert=True)
                return

            article = articles[article_index]
            await state.update_data(edit_link=article['link'], edit_title=article['title'])
            await state.set_state(KnowledgeBaseStates.waiting_for_edit_link)

            await callback.message.edit_text(
                f"Текущая ссылка: {article['link']}\nВведите новую ссылку:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"kb:edit_article_{article_index}")]
                ])
            )

        except Exception as e:
            error(f"Ошибка при начале редактирования ссылки: {str(e)}")
            await callback.answer("Произошла ошибка", show_alert=True)

    @router.callback_query(F.data.startswith("kb:delete_"))
    async def delete_article(callback: CallbackQuery):
        """Удаляет статью"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            # Получаем индекс статьи из callback_data
            article_index = int(callback.data.replace("kb:delete_", ""))
            articles = await _admin_bot.cache.get_knowledge_base()

            if article_index < 0 or article_index >= len(articles):
                await callback.answer("Статья не найдена", show_alert=True)
                return

            article = articles[article_index]

            # Создаем клавиатуру подтверждения
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Да", callback_data=f"kb:confirm_delete_{article_index}"),
                    InlineKeyboardButton(text="❌ Нет", callback_data=f"kb:edit_article_{article_index}")
                ]
            ])

            await callback.message.edit_text(
                f"Вы уверены, что хотите удалить статью?\n\n"
                f"📝 Название: {article['title']}\n"
                f"🔗 Ссылка: {article['link']}",
                reply_markup=keyboard
            )

        except Exception as e:
            error(f"Ошибка при запросе подтверждения удаления: {str(e)}")
            await callback.answer("Произошла ошибка", show_alert=True)

    @router.callback_query(F.data.startswith("kb:confirm_delete_"))
    async def confirm_delete_article(callback: CallbackQuery):
        """Подтверждает удаление статьи"""
        if not _admin_bot:
            await callback.answer("Ошибка инициализации бота", show_alert=True)
            return

        try:
            article_index = int(callback.data.replace("kb:confirm_delete_", ""))
            articles = await load_knowledge_base()

            if article_index < 0 or article_index >= len(articles):
                await callback.answer("Статья не найдена", show_alert=True)
                return

            # Удаляем статью по индексу
            del articles[article_index]
            await save_knowledge_base(articles)

            await callback.message.edit_text(
                "✅ Статья успешно удалена!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Вернуться к базе знаний", callback_data="admin:knowledge_base")]
                ])
            )

        except Exception as e:
            error(f"Ошибка при удалении статьи: {str(e)}")
            await callback.answer("Произошла ошибка при удалении статьи", show_alert=True)

    @router.message(KnowledgeBaseStates.waiting_for_edit_title)
    async def process_edit_title(message: Message, state: FSMContext):
        """Обрабатывает ввод нового названия статьи"""
        if not _admin_bot:
            await message.answer("Ошибка инициализации бота")
            return

        try:
            if not await _admin_bot.is_admin(message.from_user.id):
                await message.answer("У вас нет доступа к управлению базой знаний")
                return

            data = await state.get_data()
            link = data.get('edit_link')
            if not link:
                await message.answer("Ошибка: не найдена ссылка статьи")
                return

            articles = await load_knowledge_base()
            articles = [
                {"title": message.text, "link": a['link']} if a['link'] == link else a
                for a in articles
            ]
            await save_knowledge_base(articles)

            await message.answer(
                "✅ Название статьи успешно обновлено!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Вернуться к базе знаний", callback_data="admin:knowledge_base")]
                ])
            )
            await state.clear()

        except Exception as e:
            error(f"Ошибка при обработке нового названия: {str(e)}")
            await message.answer("Произошла ошибка при обновлении названия")

    @router.message(KnowledgeBaseStates.waiting_for_edit_link)
    async def process_edit_link(message: Message, state: FSMContext):
        """Обрабатывает ввод новой ссылки"""
        if not _admin_bot:
            await message.answer("Ошибка инициализации бота")
            return

        try:
            if not await _admin_bot.is_admin(message.from_user.id):
                await message.answer("У вас нет доступа к управлению базой знаний")
                return

            data = await state.get_data()
            old_link = data.get('edit_link')
            title = data.get('edit_title')

            if not old_link or not title:
                await message.answer("Ошибка: не найдены данные статьи")
                return

            articles = await load_knowledge_base()
            articles = [
                {"title": title, "link": message.text} if a['link'] == old_link else a
                for a in articles
            ]
            await save_knowledge_base(articles)

            await message.answer(
                "✅ Ссылка статьи успешно обновлена!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Вернуться к базе знаний", callback_data="admin:knowledge_base")]
                ])
            )
            await state.clear()

        except Exception as e:
            error(f"Ошибка при обработке новой ссылки: {str(e)}")
            await message.answer("Произошла ошибка при обновлении ссылки")
