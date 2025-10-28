import asyncio
import logging
from os import getenv
from typing import Optional, Tuple, Any

from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from dotenv import load_dotenv

from src.bots.admin.handlers.admin_handlers import setup_handlers
from src.bots.admin.handlers.admin_management_handlers import setup_admin_management_handlers
from src.bots.admin.handlers.knowledge_base_handlers import setup_knowledge_base_handlers
from src.core.logg_cfg import info, warn, error, TG, TelegramLogHandler
from src.data.keyboards.admin_keyb import *
from src.infrastructure.repository.db import DB_run
from src.infrastructure.services.cache.cache import GlobalCache

# Настройка логирования
logger = logging.getLogger('bot_admin')

# Глобальные переменные
_admin_bot: Optional['AdminBot'] = None
_initialized: bool = False

# Константы
ADMIN_ID: int = 7452540653  # ID администратора для логов


class AdminBot:
    def __init__(self, global_cache: GlobalCache, db: Optional[Any] = None) -> None:
        self.db = db
        self.global_cache = global_cache
        self.cache = global_cache  # Теперь сохраняем ссылку на весь объект GlobalCache
        self._initialized = False
        self.bot: Optional[Bot] = None
        self.dp: Optional[Dispatcher] = None
        self.router = Router()

    async def initialize(self) -> None:
        """Инициализирует состояние бота"""
        if self._initialized:
            warn("AdminBot уже инициализирован")
            return

        try:
            # Создаем экземпляры бота и диспетчера
            from aiogram.client.session.aiohttp import AiohttpSession
            from aiogram.client.telegram import TelegramAPIServer
            local_server = TelegramAPIServer.from_base('http://telegram-bot-api:8081')
            session = AiohttpSession(api=local_server)
            api_url = getenv("TELEGRAM_API_URL", "http://localhost:8081")
            self.bot = Bot(
                token=getenv('ADMIN_BOT_TOKEN'),
                default=DefaultBotProperties(
                    parse_mode='HTML'
                ), session=session
            )
            self.router = Router()
            self.dp = Dispatcher()
            self.dp.include_router(self.router)
            # В aiogram 3.x диспетчер автоматически связывается с ботом при запуске поллинга
            info("Созданы экземпляры бота и диспетчера")

            # Настраиваем логгер
            self.tg_handler = TelegramLogHandler(self.bot, ADMIN_ID)
            self.tg_handler.setLevel(logging.INFO)
            self.tg_handler.addFilter(lambda record: record.levelno >= logging.INFO)
            self.tg_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
            self.tg_handler.setCallback(
                lambda e: error(f"Ошибка в tg_handler: {str(e)}"))
            # Добавляем обработчик в корневой логгер
            logging.getLogger().addHandler(self.tg_handler)
            info("Настроен логгер")
            info(f'Сессия бот админ: {session}')
            # Используем переданное подключение к БД или создаем новое
            if self.db is None:
                self.db = await DB_run()
            info("Подключена база данных")

            # Инициализируем кэш
            await self._init_cache()

            # Регистрируем обработчики
            setup_handlers(self.router, self)
            setup_admin_management_handlers(self.router, self)
            setup_knowledge_base_handlers(self.router, self)
            info("Настроены обработчики")

            self._initialized = True
            info("AdminBot успешно инициализирован")

        except Exception as e:
            error(f"Ошибка инициализации AdminBot: {str(e)}")
            if self.bot:
                await self.bot.session.close()
            raise

    async def _init_cache(self) -> None:
        """Инициализирует кэш"""
        try:
            # Инициализируем кэш админов в глобальном кэше
            if 'admins' not in self.global_cache.admin_bot:
                self.global_cache.admin_bot['admins'] = set()
                info("Инициализирован кэш админов в глобальном кэше")

            # Инициализируем кэш базы знаний
            if 'knowledge_base' not in self.global_cache.admin_bot:
                self.global_cache.admin_bot['knowledge_base'] = []
                info("Инициализирован кэш базы знаний")

            # Обновляем кэш из базы данных
            await self.global_cache.update_cache()
            info("Кэш обновлен из базы данных")

        except Exception as e:
            error(f"Ошибка при инициализации кэша: {str(e)}")
            raise

    async def is_admin(self, user_id: int) -> bool:
        """Проверяет, является ли пользователь админом"""
        return user_id in self.cache.admin_bot['admins']

    async def shutdown(self) -> None:
        """Корректно завершает работу бота"""
        # await self.cache.shutdown()

        # Удаляем TelegramLogHandler из логгера
        if hasattr(self, 'tg_handler') and self.tg_handler in logging.getLogger().handlers:
            logging.getLogger().removeHandler(self.tg_handler)
            info("TelegramLogHandler удален из логгера")

        # Закрываем сессию бота
        if self.bot:
            await self.bot.session.close()
            info("Сессия AdminBot закрыта")

    async def init_bot(self, use_webhook: bool = False) -> None:
        """Инициализирует бота"""
        try:
            if self._initialized:
                return

            # Инициализируем кэш
            await self._init_cache()

            # Инициализируем бота
            from aiogram.client.session.aiohttp import AiohttpSession
            from aiogram.client.telegram import TelegramAPIServer
            local_server = TelegramAPIServer.from_base('http://telegram-bot-api:8081')
            session = AiohttpSession(api=local_server)

            self.bot = Bot(
                token=getenv('ADMIN_BOT_TOKEN'),
                default=DefaultBotProperties(
                    parse_mode='HTML'
                ), session=session
            )

            # Запускаем периодические задачи
            self._update_cache_task = asyncio.create_task(self._periodic_update_cache())

            self._initialized = True
            info("AdminBot успешно инициализирован")
        except Exception as e:
            error(f"Ошибка при инициализации AdminBot: {str(e)}")
            raise

    async def _periodic_update_cache(self) -> None:
        """Периодически обновляет кэш"""
        while True:
            try:
                await self.global_cache.update_cache()
                info("Кэш обновлен")
            except Exception as e:
                error(f"Ошибка при обновлении кэша: {str(e)}")
            await asyncio.sleep(300)  # Обновляем каждые 5 минут


async def init_bot(global_cache: GlobalCache, use_webhook: bool = False, db: Any = None) -> Tuple[Bot, Dispatcher]:
    """Инициализация бота и диспетчера"""
    global _admin_bot, _initialized

    # Если бот уже инициализирован, проверяем его состояние
    if _initialized and _admin_bot:
        try:
            # Проверяем, что бот отвечает
            await _admin_bot.bot.get_me()
            logger.info("AdminBot уже инициализирован и работает")
            return _admin_bot.bot, _admin_bot.dp
        except Exception as e:
            logger.warning(f"AdminBot не отвечает, переинициализируем: {e}")
            # Сбрасываем состояние для переинициализации
            _initialized = False
            _admin_bot = None

    try:
        # Создаем экземпляр бота
        _admin_bot = AdminBot(global_cache, db)

        # Инициализируем бота
        await _admin_bot.initialize()

        # Проверяем, что бот инициализирован корректно
        if not _admin_bot.bot or not _admin_bot.dp:
            logger.error("AdminBot не инициализирован корректно")
            raise RuntimeError("AdminBot initialization failed")

        # Устанавливаем бота в кэш
        global_cache.set_bot(_admin_bot.bot)

        # Проверяем текущий вебхук
        webhook_info = await _admin_bot.bot.get_webhook_info()
        
        if use_webhook:
            # Если требуется режим вебхука, проверяем и устанавливаем его
            domain = getenv("DOMAIN")
            webhook_path = getenv("WEBHOOK_ADMIN_PATH")
            
            if not domain or not webhook_path:
                raise RuntimeError("Не настроены переменные окружения для вебхука (DOMAIN или WEBHOOK_ADMIN_PATH)")
            
            # Для локального API используем HTTP, для облачного - HTTPS
            is_local_api = getenv('TELEGRAM_BOT_API_URL', '').startswith('http://')
            if is_local_api or domain.startswith("localhost") or domain.startswith("127.0.0.1"):
                webhook_url = f"http://{domain}{webhook_path}"
            else:
                webhook_url = f"https://{domain}{webhook_path}"
            
            if webhook_info.url != webhook_url:
                # Удаляем существующий вебхук
                await _admin_bot.bot.delete_webhook(drop_pending_updates=True)
                
                # Устанавливаем новый вебхук
                await _admin_bot.bot.set_webhook(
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
                await _admin_bot.bot.delete_webhook(drop_pending_updates=True)
                logger.info("Вебхук успешно удален")
            else:
                logger.info("Вебхук не установлен, готов к поллингу")

        # Проверяем, что бот отвечает
        try:
            await _admin_bot.bot.get_me()
        except Exception as e:
            logger.error(f"Бот не отвечает после инициализации: {e}")
            raise RuntimeError("Bot is not responding after initialization")

        _initialized = True
        logger.info("AdminBot успешно инициализирован")
        return _admin_bot.bot, _admin_bot.dp

    except Exception as e:
        logger.error(f"Ошибка при инициализации AdminBot: {e}")
        if _admin_bot and _admin_bot.bot:
            await _admin_bot.bot.session.close()
        # Сбрасываем состояние при ошибке
        _initialized = False
        _admin_bot = None
        raise


async def shutdown_bot(bot: Bot) -> None:
    """Корректно завершает работу админ бота"""
    global _admin_bot

    try:
        if _admin_bot:
            await _admin_bot.shutdown()
            _admin_bot = None
        info("AdminBot успешно остановлен")
    except Exception as e:
        error(f"Ошибка при остановке AdminBot: {str(e)}")
        raise


async def main():
    global _admin_bot
    load_dotenv('../../../.env')
    bot_token = getenv('ADMIN_BOT_TOKEN')
    bot = None

    try:
        # Получаем кэш из server.py
        from src.infrastructure.services.cache.cache import global_cache

        # Преобразуем кэш в словарь для передачи в бота
        # cache_dict = global_cache.to_dict()

        bot, dp = await init_bot(global_cache, use_webhook=False)

        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s - %(levelname)s - %(message)s"
        )
        # Removed duplicate setup_logger call
        # logger, tg_handler = await setup_logger(send_func=lambda text: send_message(bot, ADMIN_ID, text))
        # if tg_handler:
        #     await asyncio.create_task(tg_handler.start())

        try:
            me = await bot.get_me()
            logging.info(f"Бот @{me.username} запущен")
            info(TG, "Бот запущен.")
        except Exception as e:
            logging.critical(f"Ошибка запуска бота: {e}")
            return

        await dp.start_polling(bot)
    except RuntimeError as e:
        error(str(e))
        return
    except Exception as e:
        error(f"Ошибка при запуске бота: {e}")
        raise
    finally:
        if bot:
            if _admin_bot:
                await _admin_bot.shutdown()
            await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except RuntimeError:
        pass
    except Exception as e:
        error(f"Критическая ошибка: {e}")
