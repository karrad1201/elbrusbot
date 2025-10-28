import asyncio
import logging
import os
import time
from os import getenv
from typing import Dict, Any, Optional, Set, Tuple

from dotenv import load_dotenv

# Загружаем переменные окружения из .env файла
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
load_dotenv(os.path.join(project_root, '.env'))

# Получаем токены из переменных окружения
SUPPORT_BOT_TOKEN = os.getenv('SUPPORT_BOT_TOKEN')
if not SUPPORT_BOT_TOKEN:
    raise ValueError("SUPPORT_BOT_TOKEN не найден в переменных окружения")

from aiogram import Bot, Dispatcher, types, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message as TelegramMessage
from aiogram.client.telegram import TelegramAPIServer

from src.bots.support.facts import get_fact
from src.bots.support.handlers.auth_handlers import (
    handle_auth_command,
    API_BASE_URL, get_session, get_user_sessions, get_sessions_keyboard
)
from src.bots.support.handlers.appeal_handlers import setup_appeal_handlers
from src.bots.support.handlers.admin_handlers import setup_admin_handlers
from src.bots.support.handlers.message_handlers import setup_message_handlers
from src.bots.support.handlers.callback_handlers import setup_callback_handlers
from src.bots.support.logger.supportlogger import admin_id, logger
from src.core.logg_cfg import info, warn, error, TelegramLogHandler
from src.data.keyboards.support_keyb import *
from src.infrastructure.repository.db import DB_run
from src.infrastructure.services.cache.cache import GlobalCache, global_cache

# Глобальные переменные
_bot_instance = None
_initialized = False

# Константы
BAN_CACHE_UPDATE_INTERVAL: int = 300
MESSAGE_CACHE_FLUSH_INTERVAL: int = 10
CACHE_UPDATE_INTERVAL: int = 60


class SupportBot:
    def __init__(self, global_cache: GlobalCache, db: Optional[Any] = None) -> None:
        self.db = db
        self.global_cache = global_cache
        self.cache = global_cache.support_bot
        self._initialized = False
        self._message_cache_task: Optional[asyncio.Task] = None
        self._notification_cache_task: Optional[asyncio.Task] = None
        self._appeals_cache_task: Optional[asyncio.Task] = None
        self._ban_cache_task: Optional[asyncio.Task] = None
        self._cache_cleanup_task: Optional[asyncio.Task] = None
        self.bot: Optional[Bot] = None
        self.dp: Optional[Dispatcher] = None
        self.user_appeal_cooldown: Dict[int, float] = {}
        self.APPEAL_COOLDOWN = 300
        self.MAX_RETRIES = 3
        self.RETRY_DELAY = 1
        self.router = Router()
        # Словарь с человекочитаемыми названиями категорий
        self.theme_names = {
            'auth': 'Проблемы с авторизацией',
            'payment': 'Оплата',
            'connection': 'Подключение',
            'other': 'Другое'
        }
        info(f"Инициализирован SupportBot с кэшем: {self.cache}")

    async def initialize(self) -> None:
        """Инициализирует состояние бота"""
        if self._initialized:
            warn("SupportBot уже инициализирован")
            return

        try:
            print("[DEBUG] Шаг 1: Создание экземпляров бота и диспетчера")
            # Создаем экземпляры бота и диспетчера
            from aiogram.client.session.aiohttp import AiohttpSession
            from aiogram.client.telegram import TelegramAPIServer
            local_server = TelegramAPIServer.from_base('http://telegram-bot-api:8081')
            session = AiohttpSession(api=local_server)
            self.bot = Bot(
                token=SUPPORT_BOT_TOKEN,
                default=DefaultBotProperties(
                    parse_mode='HTML'
                ),
                session=session
            )
            self.router = Router()
            self.dp = Dispatcher()
            self.dp.include_router(self.router)
            # В aiogram 3.x диспетчер автоматически связывается с ботом при запуске поллинга
            info("Созданы экземпляры бота и диспетчера")
            print("[DEBUG] Шаг 1: Экземпляры бота и диспетчера созданы")

            # Настраиваем логгер
            print("[DEBUG] Шаг 2: Настройка логгера")
            self.tg_handler = TelegramLogHandler(self.bot, admin_id)
            self.tg_handler.setLevel(logging.INFO)
            self.tg_handler.addFilter(lambda record: record.levelno >= logging.INFO)
            self.tg_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
            self.tg_handler.setCallback(
                lambda t: t.result() if not t.exception() else error(f"Ошибка в tg_handler: {t.exception()}"))
            # Добавляем обработчик в корневой логгер
            logging.getLogger().addHandler(self.tg_handler)
            info("Настроен логгер")
            print("[DEBUG] Шаг 2: Логгер настроен")

            # Используем переданное подключение к БД или создаем новое
            print("[DEBUG] Шаг 3: Подключение к базе данных")
            if self.db is None:
                self.db = await DB_run()
            info("Подключена база данных")
            print(f"[DEBUG] Шаг 3: БД подключена: {self.db}")

            # Инициализируем кэш и запускаем периодические задачи только после того, как БД будет готова
            try:
                print("[DEBUG] Шаг 4: Инициализация кэша")
                # Инициализируем кэш
                if 'notification_users' not in self.cache:
                    self.cache['notification_users'] = set()
                if 'banned_users' not in self.cache:
                    self.cache['banned_users'] = set()
                if 'active_appeals' not in self.cache:
                    self.cache['active_appeals'] = {}
                if 'last_update' not in self.cache:
                    self.cache['last_update'] = time.time()
                info(f"Кэш инициализирован: {self.cache}")
                print(f"[DEBUG] Шаг 4: Кэш инициализирован: {self.cache}")

                # Предварительная загрузка кэша, чтобы убедиться в готовности БД
                print("[DEBUG] Шаг 5: update_banned_users_cache")
                await self.update_banned_users_cache()
                print("[DEBUG] Шаг 5: update_active_appeals_cache")
                await self.update_active_appeals_cache()
                info("Кэш забаненных пользователей и активных обращений успешно обновлен после подключения к БД.")
                print("[DEBUG] Шаг 5: Кэш забаненных пользователей и активных обращений обновлен")

                # Запускаем периодические задачи
                print("[DEBUG] Шаг 6: Запуск фоновых задач")
                self._message_cache_task = asyncio.create_task(self._periodic_flush_messages())
                self._notification_cache_task = asyncio.create_task(self._periodic_update_notification_cache())
                self._appeals_cache_task = asyncio.create_task(self._periodic_update_appeals_cache())
                self._ban_cache_task = asyncio.create_task(self._periodic_update_ban_cache())
                self._cache_cleanup_task = asyncio.create_task(self._periodic_cache_cleanup())
                info("Запущены периодические задачи")
                print("[DEBUG] Шаг 6: Фоновые задачи запущены")
            except Exception as cache_e:
                error(f"Ошибка при инициализации или обновлении кэша после подключения к БД: {str(cache_e)}")
                print(f"[DEBUG] Ошибка при инициализации или обновлении кэша после подключения к БД: {cache_e}")
                raise

            # Регистрируем обработчики
            print("[DEBUG] Шаг 7: Регистрация обработчиков")
            await setup_handlers(self.router, self)
            info("Настроены обработчики")
            print("[DEBUG] Шаг 7: Обработчики зарегистрированы")

            self._initialized = True
            info("SupportBot успешно инициализирован")
            print("[DEBUG] Шаг 8: SupportBot успешно инициализирован")

        except Exception as e:
            error(f"Ошибка инициализации SupportBot: {str(e)}")
            print(f"[DEBUG] Ошибка инициализации SupportBot: {e}")
            if self.bot:
                await self.bot.session.close()
            raise

    async def _periodic_cache_cleanup(self) -> None:
        """Периодически очищает кэш"""
        while True:
            try:
                await asyncio.sleep(300)  # 5 минут
                current_time = time.time()

                # Очищаем устаревшие данные из кэша
                if 'last_update' in self.cache and current_time - self.cache['last_update'] > 3600:  # 1 час
                    self.cache['notification_users'] = set()
                    self.cache['banned_users'] = set()
                    self.cache['active_appeals'] = {}
                    self.cache['last_update'] = current_time
                    info("Кэш очищен из-за устаревания")

            except asyncio.CancelledError:
                break
            except Exception as e:
                error(f"Ошибка в задаче очистки кэша: {str(e)}")
                await asyncio.sleep(60)

    async def _periodic_flush_messages(self) -> None:
        """Периодически сбрасывает кэш сообщений в БД"""
        while True:
            try:
                await asyncio.sleep(MESSAGE_CACHE_FLUSH_INTERVAL)
                if 'message_cache' in self.cache and self.cache['message_cache']:
                    await self.flush_message_cache()
            except asyncio.CancelledError:
                if 'message_cache' in self.cache and self.cache['message_cache']:
                    await self.flush_message_cache()
                break
            except Exception as e:
                error(f"Ошибка при периодическом сбросе кэша сообщений: {str(e)}")

    async def _periodic_update_notification_cache(self) -> None:
        """Периодически обновляет кэш уведомлений"""
        while True:
            try:
                await self.global_cache.update_cache()
                info("Кэш уведомлений обновлен")
            except Exception as e:
                error(f"Ошибка при обновлении кэша уведомлений: {str(e)}")
            await asyncio.sleep(300)  # Обновляем каждые 5 минут

    async def _periodic_update_appeals_cache(self) -> None:
        """Периодически обновляет кэш активных обращений"""
        while True:
            try:
                await asyncio.sleep(CACHE_UPDATE_INTERVAL)
                await self.update_active_appeals_cache()
            except asyncio.CancelledError:
                break
            except Exception as e:
                error(f"Ошибка при обновлении кэша обращений: {str(e)}")

    async def _periodic_update_ban_cache(self) -> None:
        """Периодически обновляет кэш бана пользователей"""
        while True:
            try:
                await asyncio.sleep(BAN_CACHE_UPDATE_INTERVAL)
                await self.update_banned_users_cache()
            except asyncio.CancelledError:
                break
            except Exception as e:
                error(f"Ошибка при обновлении кэша бана: {str(e)}")

    async def update_active_appeals_cache(self) -> None:
        """Обновляет кэш активных обращений"""
        if not self.db:
            info("База данных не инициализирована")
            return

        try:
            appeals = await self.db.get_active_appeals()
            if not appeals:
                info("Получен пустой список обращений из БД")
                self.cache['active_appeals'] = {}
                return

            appeals_dict = {
                str(appeal['id']): {
                    'id': appeal['id'],
                    'user_id': appeal['user_id'],
                    'agent_id': appeal.get('agent_id'),
                    'theme': appeal.get('theme'),
                    'name': appeal.get('name'),
                    'description': appeal.get('description'),
                    'status': appeal.get('status', 'open'),
                    'created_at': appeal.get('created_at'),
                    'updated_at': appeal.get('updated_at')
                } for appeal in appeals
            }

            self.cache['active_appeals'] = appeals_dict
            self.cache['last_update'] = time.time()
            info(f"Кэш активных обращений обновлен: {appeals_dict}")
        except Exception as e:
            error(f"Ошибка при обновлении кэша активных обращений: {str(e)}")
            raise

    async def update_banned_users_cache(self) -> None:
        """Обновляет кэш забаненных пользователей"""
        if not self.db:
            info("База данных не инициализирована")
            return

        try:
            banned = await self.db.get_banned_users()
            new_banned_cache: Set[int] = {int(user['user_id']) for user in banned if 'user_id' in user}
            self.cache['banned_users'] = new_banned_cache
            info(f"Кэш забаненных пользователей обновлен. ID пользователей: {new_banned_cache}")
        except Exception as e:
            error(f"Ошибка при обновлении кэша забаненных пользователей: {str(e)}")
            raise

    async def add_message_to_cache(self, message_data: Dict[str, Any]) -> None:
        """Добавляет сообщение в кэш"""
        try:
            if 'message_cache' not in self.cache:
                self.cache['message_cache'] = []

            if len(self.cache['message_cache']) >= 100:  # MAX_MESSAGE_CACHE_SIZE
                await self.flush_message_cache()

            self.cache['message_cache'].append(message_data)
        except Exception as e:
            error(f"Ошибка при добавлении сообщения в кэш: {str(e)}")

    async def flush_message_cache(self) -> None:
        """Сохраняет сообщения из кэша в БД"""
        if not self.cache.get('message_cache') or not self.db:
            return

        try:
            for msg_data in self.cache['message_cache']:
                await self.db.add_message(
                    appeal_id=msg_data['appeal_id'],
                    user_id=msg_data['user_id'],
                    text=msg_data['text'],
                    message_id=msg_data['message_id'],
                    is_notification=False
                )
            info(f"Записано {len(self.cache['message_cache'])} сообщений в БД")
            self.cache['message_cache'] = []
        except Exception as e:
            error(f"Ошибка записи кэша сообщений: {str(e)}")
            raise

    async def is_notification_enabled(self, user_id: int) -> bool:
        """Проверяет, включены ли уведомления для пользователя"""
        try:
            # Проверяем наличие множества notification_users в глобальном кэше
            if 'notification_users' not in self.global_cache.support_bot:
                error("Множество notification_users отсутствует в глобальном кэше")
                return False

            # Проверяем, что notification_users является множеством
            if not isinstance(self.global_cache.support_bot['notification_users'], set):
                error("notification_users не является множеством")
                return False

            # Проверяем наличие пользователя в множестве
            is_enabled = user_id in self.global_cache.support_bot['notification_users']
            info(f"Проверка уведомлений для пользователя {user_id}: {'включены' if is_enabled else 'отключены'}")
            info(f"Текущее состояние кэша уведомлений: {self.global_cache.support_bot['notification_users']}")
            return is_enabled

        except Exception as e:
            error(f"Ошибка при проверке уведомлений для пользователя {user_id}: {str(e)}")
            return False

    async def is_banned(self, user_id: int) -> bool:
        """Проверяет, забанен ли пользователь"""
        try:
            return user_id in self.cache['banned_users']
        except Exception as e:
            error(f"Ошибка при проверке бана пользователя {user_id}: {str(e)}")
            return False

    async def get_active_appeal(self, user_id: int) -> Optional[Tuple[int, Dict[str, Any]]]:
        """Получает активное обращение пользователя"""
        try:
            info(f"Поиск активного обращения для пользователя {user_id}")

            # Сначала проверяем кэш
            if 'active_appeals' not in self.cache:
                info("Словарь active_appeals отсутствует в кэше")
                return None

            # Ищем обращение в кэше
            for appeal_id, appeal_data in self.cache['active_appeals'].items():
                if appeal_data.get('user_id') == user_id or appeal_data.get('agent_id') == user_id:
                    if appeal_data.get('status') != 'closed':
                        info(f"Найдено обращение {appeal_id} в кэше")
                        return int(appeal_id), appeal_data

            # Если нет в кэше, проверяем в БД
            admin = await self.db.get_admin_by_user_id(user_id)
            info(f"Пользователь {user_id} {'является' if admin else 'не является'} админом")

            if admin:
                # Используем внутренний ID администратора для поиска активного обращения
                appeal = await self.db.get_active_appeal_by_agent(admin['id'])
            else:
                appeal = await self.db.get_last_user_appeal(user_id)

            info(f"Поиск обращения для пользователя {user_id}: {appeal}")

            if appeal and appeal.get('status') != 'closed':
                # Добавляем в кэш
                if 'active_appeals' not in self.cache:
                    self.cache['active_appeals'] = {}
                self.cache['active_appeals'][str(appeal['id'])] = appeal
                info(f"Обращение {appeal['id']} добавлено в кэш")
                return appeal['id'], appeal

            info(f"Активное обращение для {user_id} не найдено")
            return None
        except Exception as e:
            error(f"Ошибка при получении активного обращения: {str(e)}")
            return None

    async def shutdown(self) -> None:
        """Корректно завершает работу бота"""
        tasks = [
            self._message_cache_task,
            self._notification_cache_task,
            self._appeals_cache_task,
            self._ban_cache_task,
            self._cache_cleanup_task
        ]

        for task in tasks:
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        if self.cache.get('message_cache') and self.cache['message_cache']:
            await self.flush_message_cache()

        # Удаляем TelegramLogHandler из логгера
        if hasattr(self, 'tg_handler') and self.tg_handler in logging.getLogger().handlers:
            logging.getLogger().removeHandler(self.tg_handler)
            info("TelegramLogHandler удален из логгера")

        # Закрываем сессию бота
        if self.bot:
            await self.bot.session.close()
            info("Сессия SupportBot закрыта")

    async def can_create_appeal(self, user_id: int) -> bool:
        """Проверяет, может ли пользователь создать новое обращение"""
        current_time = time.time()
        last_appeal_time = self.user_appeal_cooldown.get(user_id, 0)

        if current_time - last_appeal_time < self.APPEAL_COOLDOWN:
            return False

        self.user_appeal_cooldown[user_id] = current_time
        return True

    async def init_bot(self, use_webhook: bool = False) -> None:
        """Инициализирует бота"""
        try:
            if self._initialized:
                return

            # Инициализируем кэш
            await self._init_cache()

            # Предварительно загружаем фото в кэш
            await self._preload_photos()
            from aiogram.client.session.aiohttp import AiohttpSession
            from aiogram.client.telegram import TelegramAPIServer
            local_server = TelegramAPIServer.from_base('http://telegram-bot-api:8081')
            session = AiohttpSession(api=local_server)

            # Инициализируем бота
            self.bot = Bot(
                token=SUPPORT_BOT_TOKEN,
                default=DefaultBotProperties(
                    parse_mode='HTML'
                ),
                session=session
            )

            # Запускаем периодические задачи
            self._update_notification_cache_task = asyncio.create_task(self._periodic_update_notification_cache())
            self._update_appeals_cache_task = asyncio.create_task(self._periodic_update_appeals_cache())
            self._update_banned_users_cache_task = asyncio.create_task(self._periodic_update_banned_users_cache())
            self._flush_message_cache_task = asyncio.create_task(self._periodic_flush_message_cache())

            self._initialized = True
            info("SupportBot успешно инициализирован")
        except Exception as e:
            error(f"Ошибка при инициализации SupportBot: {str(e)}")
            print(f"[DEBUG] Ошибка при инициализации SupportBot: {e}")
            if self.bot:
                await self.bot.session.close()
            raise

    async def _preload_photos(self) -> None:
        """Предварительно загружает фото в кэш"""
        try:
            # Список фото для предварительной загрузки
            photos = ['hello.png', 'account.png', 'support.png']
            
            for photo_name in photos:
                photo_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "photo", photo_name)
                with open(photo_path, 'rb') as photo_file:
                    photo_bytes = photo_file.read()
                await self.cache.cache_photo(photo_name, {'file_info': photo_bytes})

            info(f"Предварительно загружены фото в кэш")
        except Exception as e:
            error(f"Ошибка при предварительной загрузке фото: {str(e)}")

    async def _init_cache(self) -> None:
        """Инициализирует кэш"""
        try:
            # Инициализируем кэш уведомлений в глобальном кэше
            if 'notification_users' not in self.global_cache.support_bot:
                self.global_cache.support_bot['notification_users'] = set()
                info("Инициализирован кэш уведомлений в глобальном кэше")

            # Инициализируем кэш забаненных пользователей
            if 'banned_users' not in self.global_cache.support_bot:
                self.global_cache.support_bot['banned_users'] = set()
                info("Инициализирован кэш забаненных пользователей")

            # Инициализируем кэш активных обращений
            if 'active_appeals' not in self.global_cache.support_bot:
                self.global_cache.support_bot['active_appeals'] = {}
                info("Инициализирован кэш активных обращений")

            # Инициализируем кэш сообщений
            if 'message_cache' not in self.cache:
                self.cache['message_cache'] = []
                info("Инициализирован кэш сообщений")

            # Обновляем кэш из базы данных
            await self.global_cache.update_cache()
            info("Кэш обновлен из базы данных")

        except Exception as e:
            error(f"Ошибка при инициализации кэша: {str(e)}")
            print(f"[DEBUG] Ошибка при инициализации кэша: {e}")
            raise


class Form(StatesGroup):
    """Состояния для FSM"""
    theme = State()
    name = State()
    description = State()


async def set_commands(bot: Bot) -> None:
    """Устанавливает команды бота"""
    commands = [
        types.BotCommand(command="start", description="Главное меню"),
        types.BotCommand(command="sessions", description="Список сессий"),
        types.BotCommand(command="stop", description="Остановить разговор"),
        types.BotCommand(command="open_appeals", description="Список открытых обращений")
    ]
    await bot.set_my_commands(commands)


async def setup_handlers(router: Router, bot_state: SupportBot) -> Router:
    """Настраивает обработчики команд"""

    @router.message(Command("start"))
    async def cmd_start(message: TelegramMessage) -> None:
        if not bot_state:
            await message.answer("Ошибка инициализации бота")
            return

        user_id = message.from_user.id

        # Проверяем, не забанен ли пользователь
        if await bot_state.is_banned(user_id):
            await message.answer("Вы заблокированы и не можете использовать бота")
            return

        # Проверяем авторизацию
        if await handle_auth_command(message):
            return

        # Отправляем приветственное сообщение с фото и меню
        photo_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "photo", "hello.png")
        with open(photo_path, 'rb') as photo_file:
            photo_bytes = photo_file.read()
        await message.answer_photo(
            photo=types.BufferedInputFile(photo_bytes, filename="hello.png"),
            caption="""👋 Добро пожаловать! Это официальный бот Elbrus VPN

Нам важно, чтобы клиенты могли пользоваться сервисом на 100%, поэтому мы добавили поддержку, управление сессиями и подпиской прямо в Telegram.

👉 <b>Конкурсы, обновления и просто новости уже у нас в канале:</b>  <a href='https://t.me/elbrusvpn'>официальный телеграм канал</a> 

Сейчас вы можете выбрать подходящий раздел в зависимости от уровня вопроса:

- Сессии: Управление сессиями и подпиской.
- Поддержка: Проблемы с услугой, FAQ и другая любая помощь.

Для нас важен каждый пользователь, поэтому вы всегда можете обратиться к нам и получить поддержку!""",
            reply_markup=main_menu_keyboard
        )

    @router.message(F.text == "Сессии")
    async def show_account(message: TelegramMessage) -> None:
        if not bot_state:
            await message.answer("Ошибка инициализации бота")
            return

        user_id = message.from_user.id

        # Получаем список сессий пользователя
        try:
            sessions = await get_user_sessions(str(user_id))
            if not sessions:
                await message.answer("У вас нет активных сессий.")
                return

            # Формируем сообщение
            message_text = "📱 Ваши активные сессии:\n\n"

            # Создаем клавиатуру с кнопками для удаления
            keyboard = get_sessions_keyboard(sessions)

            await message.answer(
                message_text,
                reply_markup=keyboard
            )
        except Exception as e:
            error(f"Ошибка при получении списка сессий: {str(e)}")
            await message.answer("❌ Произошла ошибка при получении списка сессий")

    @router.message(F.text == "Тех поддержка")
    async def show_support(message: TelegramMessage) -> None:
        if not bot_state:
            await message.answer("Ошибка инициализации бота")
            return

        # Читаем фото в байтах
        photo_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "photo",
                                  "support.png")
        with open(photo_path, 'rb') as photo_file:
            photo_bytes = photo_file.read()

        await message.answer_photo(
            photo=types.BufferedInputFile(photo_bytes, filename="support.png"),
            caption="""<b>👋 Добро пожаловать в службу поддержки! </b>

Возникли проблемы с оплатой, работой сервиса, а может просто желаете уточнить некоторые моменты? — Специально для решения ваших проблем создана поддержка, где индивидуальные менеджеры понимают вас с полуслова и решают задачи еще быстрей.""",
            reply_markup=welcome_inline_keyboard,
            parse_mode='HTML'
        )

    @router.callback_query(F.data == 'FAQ')
    async def show_faq(callback: types.CallbackQuery) -> None:
        await callback.answer("FAQ пока не готов")

    @router.callback_query(F.data == 'Hist_appeal')
    async def show_hist(callback: types.CallbackQuery) -> None:
        if not bot_state:
            await callback.message.answer("Ошибка инициализации бота")
            await callback.answer()
            return

        user_id = callback.from_user.id

        # Получаем историю обращений пользователя
        appeals = await bot_state.db.get_user_appeal_history(user_id)
        if not appeals:
            await callback.message.answer("У вас пока нет обращений")
            await callback.answer()
            return

        # Формируем сообщение
        message_text = "📋 История ваших обращений:\n\n"

        for appeal in appeals:
            status_emoji = "🟢" if appeal['status'] == 'open' else "🔴"
            message_text += f"{status_emoji} #{appeal['id']} - {appeal['description'][:50]}...\n"
            message_text += f"📅 {appeal['created_at']}\n\n"

        await callback.message.answer(message_text)
        await callback.answer()

    @router.callback_query(F.data == "back_to_main")
    async def back_to_main(callback: types.CallbackQuery) -> None:
        if not bot_state:
            await callback.message.answer("Ошибка инициализации бота")
            await callback.answer()
            return

        user_id = callback.from_user.id

        # Проверяем, не забанен ли пользователь
        if await bot_state.is_banned(user_id):
            await callback.message.answer("Вы заблокированы и не можете использовать бота")
            await callback.answer()
            return

        # Получаем случайный факт
        fact = get_fact()

        # Проверяем, является ли пользователь админом
        admins = await bot_state.db.get_admins()
        admin_info = {admin['user_id']: admin['role'] for admin in admins}
        is_admin = user_id in admin_info

        # Формируем приветственное сообщение
        welcome_text = f"""👋 Добро пожаловать в службу поддержки ElbrusVPN!

{fact}

Выберите действие:"""

        # Если пользователь админ, добавляем информацию о статусе уведомлений
        if is_admin:
            notification_status = "включены" if await bot_state.is_notification_enabled(user_id) else "отключены"
            welcome_text += f"\n\n🔔 Уведомления: {notification_status}"

        await callback.message.edit_text(welcome_text, reply_markup=welcome_inline_keyboard)
        await callback.answer()

    # Настраиваем остальные обработчики
    await setup_appeal_handlers(router, bot_state)
    await setup_admin_handlers(router, bot_state)
    await setup_message_handlers(router, bot_state)
    await setup_callback_handlers(router, bot_state)

    return router


async def shutdown_bot(bot: Bot) -> None:
    """Корректно завершает работу бота
    
    Args:
        bot: Экземпляр бота для завершения
    """
    try:
        if bot:
            await bot.session.close()
            info("Сессия бота закрыта")
    except Exception as e:
        error(f"Ошибка при закрытии сессии бота: {str(e)}")


async def init_bot(global_cache: GlobalCache, use_webhook: bool = False, db: Any = None) -> Tuple[Bot, Dispatcher]:
    """Инициализация бота и диспетчера"""
    global _bot_instance, _initialized

    # Если бот уже инициализирован, проверяем его состояние
    if _initialized and _bot_instance:
        try:
            # Проверяем, что бот отвечает
            await _bot_instance.bot.get_me()
            logger.info("SupportBot уже инициализирован и работает")
            return _bot_instance.bot, _bot_instance.dp
        except Exception as e:
            logger.warning(f"SupportBot не отвечает, переинициализируем: {e}")
            # Сбрасываем состояние для переинициализации
            _initialized = False
            _bot_instance = None

    try:
        # Создаем экземпляр бота
        _bot_instance = SupportBot(global_cache, db)

        # Инициализируем бота
        await _bot_instance.initialize()

        # Проверяем, что бот инициализирован корректно
        if not _bot_instance.bot or not _bot_instance.dp:
            logger.error("SupportBot не инициализирован корректно")
            raise RuntimeError("SupportBot initialization failed")

        # Устанавливаем бота в кэш
        global_cache.set_bot(_bot_instance.bot)

        # Проверяем текущий вебхук
        try:
            webhook_info = await _bot_instance.bot.get_webhook_info()
            
            if use_webhook:
                # Если требуется режим вебхука, проверяем и устанавливаем его
                domain = getenv("DOMAIN")
                webhook_path = getenv("WEBHOOK_SUPPORT_PATH")
                if not domain or not webhook_path:
                    raise RuntimeError("Не настроены переменные окружения для вебхука (DOMAIN или WEBHOOK_SUPPORT_PATH)")
                
                # Для локального API используем HTTP, для облачного - HTTPS
                is_local_api = getenv('TELEGRAM_BOT_API_URL', '').startswith('http://')
                if is_local_api or domain.startswith("localhost") or domain.startswith("127.0.0.1"):
                    webhook_url = f"http://{domain}{webhook_path}"
                else:
                    webhook_url = f"https://{domain}{webhook_path}"
                
                if webhook_info.url != webhook_url:
                    # Удаляем существующий вебхук
                    await _bot_instance.bot.delete_webhook(drop_pending_updates=True)
                    
                    # Устанавливаем новый вебхук
                    await _bot_instance.bot.set_webhook(
                        url=webhook_url,
                        drop_pending_updates=True,
                        allowed_updates=["message", "callback_query", "chat_member"],
                        max_connections=40
                    )
                    logger.info(f"Вебхук установлен на {webhook_url}")
            else:
                # Если не требуется режим вебхука, удаляем его
                if webhook_info.url:
                    logger.info("Удаляем вебхук перед запуском поллинга...")
                    await _bot_instance.bot.delete_webhook(drop_pending_updates=True)
                    logger.info("Вебхук успешно удален")
                else:
                    logger.info("Вебхук не установлен, готов к поллингу")
        except Exception as e:
            logger.error(f"Ошибка при установке вебхука: {e}")
            raise

        # Проверяем, что бот отвечает
        try:
            await _bot_instance.bot.get_me()
        except Exception as e:
            logger.error(f"Бот не отвечает после инициализации: {e}")
            raise RuntimeError("Bot is not responding after initialization")

        _initialized = True
        logger.info("SupportBot успешно инициализирован")
        return _bot_instance.bot, _bot_instance.dp

    except Exception as e:
        logger.error(f"Ошибка при инициализации SupportBot: {e}")
        print(f"[DEBUG] Ошибка при инициализации SupportBot: {e}")
        if _bot_instance and _bot_instance.bot:
            await _bot_instance.bot.session.close()
        # Сбрасываем состояние при ошибке
        _initialized = False
        _bot_instance = None
        raise


async def main() -> None:
    """Основная функция запуска бота"""
    bot = None
    try:
        # При прямом запуске файла используем поллинг
        bot, dp = await init_bot(global_cache, use_webhook=False)
        await dp.start_polling(bot)
    except RuntimeError as e:
        error(str(e))  # Логируем ошибку только здесь
        return
    except Exception as e:
        error(f"Ошибка при запуске бота: {e}")
        raise
    finally:
        if bot:
            await shutdown_bot(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except RuntimeError:
        pass
    except Exception as e:
        error(f"Критическая ошибка: {e}")
