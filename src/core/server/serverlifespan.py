import asyncio
import os
import signal
import sys
from contextlib import asynccontextmanager
from os import getenv
from typing import AsyncGenerator, Optional, Any, Tuple
from urllib.parse import urlparse

import aiodns
import aiohttp
from aiogram import Bot, Dispatcher
from fastapi import FastAPI, Request

import src.bots.support.logger.supportlogger
from src.bots.admin import bot_admin
from src.bots.support import bot_support
from src.core.logg_cfg import info, error
from src.infrastructure.repository.db import DB_run
from src.infrastructure.services.cache.cache import global_cache, GlobalCache
from src.infrastructure.services.dbmanage.server_db import periodic_db_check
from src.infrastructure.services.logger.server_logger import logger
from aiohttp import ClientSession

# Глобальная переменная для хранения подключения к БД
db: Optional[Any] = None

bot: Optional[Bot] = None
dp: Optional[Dispatcher] = None
admin_bot: Optional[Bot] = None
admin_dp: Optional[Dispatcher] = None


def get_bots() -> Tuple[Optional[Bot], Optional[Dispatcher], Optional[Bot], Optional[Dispatcher]]:
    """Возвращает текущие экземпляры ботов и их диспетчеров"""
    return bot, dp, admin_bot, admin_dp


def set_bots(
        support_bot: Optional[Bot] = None,
        support_dp: Optional[Dispatcher] = None,
        admin_bot_instance: Optional[Bot] = None,
        admin_dp_instance: Optional[Dispatcher] = None
) -> None:
    """Устанавливает экземпляры ботов и их диспетчеров"""
    global bot, dp, admin_bot, admin_dp

    if support_bot is not None:
        bot = support_bot
    if support_dp is not None:
        dp = support_dp
    if admin_bot_instance is not None:
        admin_bot = admin_bot_instance
    if admin_dp_instance is not None:
        admin_dp = admin_dp_instance


async def handle_exit(signal_name: str) -> None:
    """Обработчик сигналов завершения работы"""
    global db
    logger.info(f"Получен сигнал {signal_name}, начинаем корректное завершение работы...")

    try:
        # Останавливаем обновление кэша
        if global_cache._update_task and not global_cache._update_task.done():
            global_cache._update_task.cancel()
            try:
                await global_cache._update_task
            except asyncio.CancelledError:
                pass
            logger.info("Обновление кэша остановлено")

        # Останавливаем ботов
        bot, dp, admin_bot, admin_dp = get_bots()
        if bot:
            try:
                # Сначала останавливаем поллинг
                if dp:
                    await dp.stop_polling()
                # Затем закрываем сессию
                await bot_support.shutdown_bot(bot)
                logger.info("SupportBot успешно остановлен")
            except Exception as e:
                logger.error(f"Ошибка при остановке SupportBot: {e}")
                # Отправляем уведомление об аварийном выключении SupportBot
                if admin_bot:
                    try:
                        await admin_bot.send_message(bot_admin.ADMIN_ID,
                                                     f"⚠️ SupportBot аварийно остановлен из-за ошибки: {e}")
                    except Exception as notify_error:
                        logger.error(f"Не удалось отправить уведомление об остановке SupportBot: {notify_error}")

        if admin_bot:
            try:
                # Сначала останавливаем поллинг
                if admin_dp:
                    await admin_dp.stop_polling()
                # Затем закрываем сессию
                await bot_admin.shutdown_bot(admin_bot)
                logger.info("AdminBot успешно остановлен")
            except Exception as e:
                logger.error(f"Ошибка при остановке AdminBot: {e}")
                # Отправляем уведомление об аварийном выключении AdminBot
                if bot:
                    try:
                        await bot.send_message(src.bots.support.logger.supportlogger.admin_id,
                                               f"⚠️ AdminBot аварийно остановлен из-за ошибки: {e}")
                    except Exception as notify_error:
                        logger.error(f"Не удалось отправить уведомление об остановке AdminBot: {notify_error}")

        # Удаляем вебхуки
        try:
            if bot:
                await bot.delete_webhook(drop_pending_updates=True)
                logger.info("Вебхук SupportBot удален")
            if admin_bot:
                await admin_bot.delete_webhook(drop_pending_updates=True)
                logger.info("Вебхук AdminBot удален")
        except Exception as e:
            logger.error(f"Ошибка при удалении вебхуков: {e}")

        # Закрываем соединение с БД
        if db:
            try:
                # Пытаемся закрыть соединение, если есть метод close
                if hasattr(db, 'close'):
                    await db.close()
                # Если есть метод disconnect, используем его
                elif hasattr(db, 'disconnect'):
                    await db.disconnect()
                # Если есть метод __aexit__, используем его
                elif hasattr(db, '__aexit__'):
                    await db.__aexit__(None, None, None)
                logger.info("Соединение с базой данных закрыто")
            except Exception as e:
                logger.error(f"Ошибка при закрытии соединения с БД: {e}")

        logger.info("Все ресурсы освобождены, завершаем работу...")

        # Даем время на завершение логов
        await asyncio.sleep(0.5)

        # Завершаем процесс
        os._exit(0)
    except Exception as e:
        logger.error(f"Ошибка при завершении работы: {e}")
        os._exit(1)


@asynccontextmanager
async def app_lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    global db, bot, dp, admin_bot, admin_dp
    use_webhook = True  # Желаемый режим работы
    test_mode = False
    logger.info(f"Запуск сервера. USE_WEBHOOK={use_webhook}, TEST_MODE={test_mode}")

    # Флаг для отслеживания фактического режима работы
    actual_polling_mode = False

    try:
        if not test_mode:
            # Инициализация базы данных
            logger.info("Инициализация базы данных...")
            max_retries = 3
            retry_delay = 5

            for attempt in range(max_retries):
                try:
                    db = await DB_run()
                    logger.info("База данных успешно инициализирована")
                    info("✅ База данных успешно инициализирована")
                    break
                except Exception as e:
                    if attempt < max_retries - 1:
                        logger.warning(
                            f"Попытка {attempt + 1} подключения к БД не удалась: {e}. Повтор через {retry_delay} сек...")
                        await asyncio.sleep(retry_delay)
                    else:
                        error(f"⚠️ Не удалось подключиться к БД после {max_retries} попыток: {e}")
                        raise

            global_cache.db = db
            db_check_task = asyncio.create_task(periodic_db_check())

        # Настройка обработчиков сигналов
        if sys.platform == 'win32':
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda s, f: asyncio.create_task(handle_exit(signal.Signals(s).name)))
        else:
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(handle_exit(signal.Signals(s).name)))

        logger.info("Начинаем инициализацию ботов...")

        # Сначала инициализируем боты без вебхуков для очистки
        temp_support_bot, _ = await bot_support.init_bot(global_cache, use_webhook=False, db=db)
        temp_admin_bot, _ = await bot_admin.init_bot(global_cache, use_webhook=False, db=db)

        # Удаляем возможные старые вебхуки
        temp_bot = Bot(token=getenv("SUPPORT_BOT_TOKEN"))
        await temp_bot.delete_webhook(drop_pending_updates=True)
        await temp_bot.session.close()

        temp_admin = Bot(token=getenv("ADMIN_BOT_TOKEN"))
        await temp_admin.delete_webhook(drop_pending_updates=True)
        await temp_admin.session.close()

        await asyncio.sleep(1)  # Даем время на обработку

        if use_webhook:
            try:
                # Инициализация ботов с вебхуками
                _support_bot, _support_dp = await bot_support.init_bot(
                    global_cache,
                    use_webhook=True,
                    db=db
                )
                _admin_bot, _admin_dp = await bot_admin.init_bot(
                    global_cache,
                    use_webhook=True,
                    db=db
                )

                # Установка вебхуков
                webhook_url = f"{getenv('WEBHOOK_BASE_URL')}{getenv('WEBHOOK_SUPPORT_PATH')}"
                await _support_bot.set_webhook(
                    url=webhook_url,
                    drop_pending_updates=True
                )

                admin_webhook_url = f"{getenv('WEBHOOK_BASE_URL')}{getenv('WEBHOOK_ADMIN_PATH')}"
                await _admin_bot.set_webhook(
                    url=admin_webhook_url,
                    drop_pending_updates=True
                )

                logger.info(f"Вебхуки установлены: SupportBot - {webhook_url}, AdminBot - {admin_webhook_url}")

            except Exception as e:
                logger.error(f"Ошибка вебхука: {e}")
                raise
        else:
            # Режим поллинга
            _support_bot, _support_dp, _admin_bot, _admin_dp = await start_bots_in_polling_mode(
                global_cache,
                db,
                reason="вебхук отключен в конфигурации"
            )

        if actual_polling_mode:
            logger.info("Запуск ботов в режиме поллинга...")
            _support_bot, _support_dp, _admin_bot, _admin_dp = await start_bots_in_polling_mode(
                global_cache,
                db,
                reason="вебхук отключен в конфигурации" if not use_webhook else "вебхук недоступен"
            )

            if not _support_bot or not _admin_bot:
                logger.error("Не удалось инициализировать боты в режиме поллинга")
                raise RuntimeError("Failed to initialize bots in polling mode")

        # Сохраняем экземпляры
        bot = _support_bot
        dp = _support_dp
        admin_bot = _admin_bot
        admin_dp = _admin_dp

        # Сохраняем в app.state
        app.state.support_bot = _support_bot
        app.state.support_dp = _support_dp
        app.state.admin_bot = _admin_bot
        app.state.admin_dp = _admin_dp

        logger.info("Инициализация ботов завершена успешно")
        yield

    except Exception as e:
        logger.error(f"Ошибка при инициализации ботов: {e}", exc_info=True)
        raise
    finally:
        try:
            # Корректное завершение работы
            if actual_polling_mode:
                # Остановка поллинга
                if app.state.support_dp:
                    try:
                        await app.state.support_dp.stop_polling()
                    except RuntimeError as e:
                        if "Polling is not started" not in str(e):
                            raise
                if app.state.admin_dp:
                    try:
                        await app.state.admin_dp.stop_polling()
                    except RuntimeError as e:
                        if "Polling is not started" not in str(e):
                            raise
            else:
                # Удаление вебхуков
                try:
                    if app.state.support_bot:
                        await app.state.support_bot.delete_webhook(drop_pending_updates=True)
                    if app.state.admin_bot:
                        await app.state.admin_bot.delete_webhook(drop_pending_updates=True)
                except Exception as e:
                    logger.error(f"Ошибка при удалении вебхуков: {e}")

            # Закрытие сессий
            if app.state.support_bot:
                await app.state.support_bot.session.close()
            if app.state.admin_bot:
                await app.state.admin_bot.session.close()

            # Закрытие БД
            if db:
                await db.shutdown()
                logger.info("Соединение с базой данных закрыто")

        except Exception as e:
            logger.error(f"Ошибка при завершении работы: {e}")
        finally:
            logger.info("Сервер остановлен")


# Main FastAPI app initialization
logger.info(f"WEBHOOK_BASE_URL: {getenv('WEBHOOK_BASE_URL')}")
logger.info(f"WEBHOOK_SUPPORT_PATH: {getenv('WEBHOOK_SUPPORT_PATH')}")
logger.info(f"WEBHOOK_ADMIN_PATH: {getenv('WEBHOOK_ADMIN_PATH')}")
logger.info(f"DOMAIN: {getenv('DOMAIN')}")
app = FastAPI(lifespan=app_lifespan)




@app.get("/health")
async def health_check(request: Request):
    logger.info("Вызов конечной точки проверки работоспособности.")
    return {"status": "ok",
            "bot_initialized": request.app.state.support_bot is not None,
            "dp_initialized": request.app.state.support_dp is not None,
            "admin_bot_initialized": request.app.state.admin_bot is not None,
            "admin_dp_initialized": request.app.state.admin_dp is not None}


# Webhook эндпоинты для обработки входящих запросов от Telegram
webhook_support_path = getenv('WEBHOOK_SUPPORT_PATH')
if webhook_support_path:
    @app.post(webhook_support_path)
    async def support_webhook(request: Request):
        try:
            logger.info("Получен вебхук для SupportBot")
            update = await request.json()
            logger.debug(f"Получено обновление: {update}")

            if not request.app.state.support_dp:
                logger.error("Диспетчер SupportBot не инициализирован")
                return {"status": "error", "message": "Dispatcher not initialized"}

            if not request.app.state.support_bot:
                logger.error("Бот SupportBot не инициализирован")
                return {"status": "error", "message": "Bot not initialized"}

            logger.info("Обрабатываем обновление через диспетчер SupportBot")
            await request.app.state.support_dp.feed_webhook_update(request.app.state.support_bot, update)
            logger.info("Обновление успешно обработано")
            return {"status": "ok"}
        except Exception as e:
            logger.error(f"Ошибка при обработке вебхука SupportBot: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}

webhook_admin_path = getenv('WEBHOOK_ADMIN_PATH')
if webhook_admin_path:
    @app.post(webhook_admin_path)
    async def admin_webhook(request: Request):
        try:
            logger.info("Получен вебхук для AdminBot")
            update = await request.json()
            logger.debug(f"Получено обновление: {update}")

            if not request.app.state.admin_dp:
                logger.error("Диспетчер AdminBot не инициализирован")
                return {"status": "error", "message": "Dispatcher not initialized"}

            if not request.app.state.admin_bot:
                logger.error("Бот AdminBot не инициализирован")
                return {"status": "error", "message": "Bot not initialized"}

            logger.info("Обрабатываем обновление через диспетчер AdminBot")
            await request.app.state.admin_dp.feed_webhook_update(request.app.state.admin_bot, update)
            logger.info("Обновление успешно обработано")
            return {"status": "ok"}
        except Exception as e:
            logger.error(f"Ошибка при обработке вебхука AdminBot: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}


async def start_bots_in_polling_mode(global_cache: GlobalCache, db: Any, reason: str = "неизвестная причина") -> Tuple[
    Optional[Bot], Optional[Dispatcher], Optional[Bot], Optional[Dispatcher]]:
    """Запускает ботов в режиме поллинга с предварительным удалением вебхуков"""
    logger.info(f"Запуск ботов в режиме поллинга. Причина: {reason}")

    try:
        # Сначала удаляем все вебхуки
        support_bot, _ = await bot_support.init_bot(global_cache, use_webhook=False, db=db)
        admin_bot, _ = await bot_admin.init_bot(global_cache, use_webhook=False, db=db)

        if support_bot:
            await support_bot.delete_webhook(drop_pending_updates=True)
            await asyncio.sleep(0.5)
        if admin_bot:
            await admin_bot.delete_webhook(drop_pending_updates=True)
            await asyncio.sleep(0.5)

        # Теперь инициализируем ботов для поллинга
        _support_bot, _support_dp = await bot_support.init_bot(global_cache, use_webhook=False, db=db)
        _admin_bot, _admin_dp = await bot_admin.init_bot(global_cache, use_webhook=False, db=db)

        if not _support_bot or not _support_dp or not _admin_bot or not _admin_dp:
            logger.error("Не удалось инициализировать боты")
            return None, None, None, None

        # Запускаем поллинг
        asyncio.create_task(_support_dp.start_polling(_support_bot))
        asyncio.create_task(_admin_dp.start_polling(_admin_bot))

        logger.info("Боты успешно запущены в режиме поллинга")
        return _support_bot, _support_dp, _admin_bot, _admin_dp

    except Exception as e:
        logger.error(f"Ошибка при запуске поллинга: {e}")
        return None, None, None, None


async def check_domain_availability(domain: str) -> bool:
    """Проверяет доступность домена и сервера"""
    try:
        # Извлекаем домен из URL
        parsed_url = urlparse(domain)
        domain = parsed_url.netloc
        scheme = parsed_url.scheme or 'https'  # По умолчанию используем HTTPS

        logger.info(f"Проверяем доступность домена {domain}...")

        # Создаем DNS resolver
        resolver = aiodns.DNSResolver()

        try:
            # Пробуем получить A-запись
            logger.debug(f"Запрашиваем A-запись для {domain}...")
            records = await resolver.query(domain, 'A')
            if not records:
                logger.error(f"Домен {domain} недоступен (нет A-записи)")
                return False

            ip_address = records[0].host
            logger.info(f"Домен {domain} имеет IP: {ip_address}")

            # Проверяем доступность сервера
            try:
                # Пробуем подключиться к серверу
                logger.debug(f"Проверяем доступность сервера {domain}...")
                async with aiohttp.ClientSession() as session:
                    try:
                        # Пробуем сделать HEAD-запрос
                        logger.debug(f"Отправляем HEAD-запрос к {scheme}://{domain}...")
                        async with session.head(f"{scheme}://{domain}",
                                                timeout=aiohttp.ClientTimeout(total=5),
                                                ssl=False) as response:
                            if response.status < 400:  # Любой успешный статус
                                logger.info(f"Сервер {domain} доступен (статус: {response.status})")
                                return True
                            else:
                                logger.error(f"Сервер {domain} недоступен (статус: {response.status})")
                                return False
                    except aiohttp.ClientError as e:
                        logger.error(f"Сервер {domain} недоступен (ошибка HTTP: {e})")
                        return False

            except Exception as e:
                logger.error(f"Ошибка при проверке доступности сервера {domain}: {e}")
                return False

        except aiodns.error.DNSError as e:
            logger.error(f"Домен {domain} недоступен (DNS ошибка: {e})")
            return False

    except Exception as e:
        logger.error(f"Ошибка при проверке домена {domain}: {e}")
        return False


async def setup_webhooks(bot: Bot, webhook_url: str) -> bool:
    """Настраивает вебхуки для ботов с обработкой Flood Control"""
    max_retries = 3
    base_delay = 1.0  # Начальная задержка в секундах

    for attempt in range(max_retries):
        try:
            if not webhook_url:
                logger.error("URL вебхука не указан")
                return False

            logger.info(f"Попытка {attempt + 1} настройки вебхука для URL: {webhook_url}")

            # Проверяем, используется ли локальный API
            is_local_api = getenv('TELEGRAM_BOT_API_URL', '').startswith('http://')

            if is_local_api:
                logger.info("Локальный API - используем HTTP для вебхуков")
                if webhook_url.startswith('https://'):
                    webhook_url = webhook_url.replace('https://', 'http://')
            else:
                logger.info("Облачный API - используем HTTPS для вебхуков")
                if webhook_url.startswith('http://'):
                    webhook_url = webhook_url.replace('http://', 'https://')

            # Удаляем старый вебхук
            await bot.delete_webhook(drop_pending_updates=True)
            await asyncio.sleep(base_delay * (attempt + 1))  # Увеличиваем задержку с каждой попыткой

            # Устанавливаем новый вебхук
            os.getenv()
            await bot.set_webhook(
                url=webhook_url,
                secret_token=os.getenv('WEBHOOK_SECRET'),
                drop_pending_updates=True,
                allowed_updates=["message", "callback_query"],
                max_connections=100
            )
            await asyncio.sleep(base_delay)

            # Проверяем установку
            webhook_info = await bot.get_webhook_info()
            if webhook_info.url != webhook_url:
                logger.error(f"Вебхук не установлен. Ожидался: {webhook_url}, получен: {webhook_info.url}")
                continue  # Пробуем снова

            logger.info("Вебхук успешно установлен")
            return True

        except Exception as e:
            if "Flood control exceeded" in str(e):
                wait_time = base_delay * (attempt + 2)  # Увеличиваем задержку
                logger.warning(f"Flood control, ждем {wait_time} сек перед повторной попыткой...")
                await asyncio.sleep(wait_time)
            else:
                logger.error(f"Ошибка настройки вебхука: {e}")
                return False

    logger.error(f"Не удалось установить вебхук после {max_retries} попыток")
    return False
