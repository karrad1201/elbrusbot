import asyncio
from typing import Any, Optional

import src.infrastructure
from src.core.logg_cfg import info, error
from src.infrastructure.repository.db import DB_run
from src.infrastructure.services.cache.cache import global_cache
from src.infrastructure.services.logger.server_logger import logger
from sqlalchemy.sql import text


async def check_db_availability(db: Any) -> bool:
    """Проверяет доступность базы данных

    Args:
        db: Подключение к базе данных

    Returns:
        bool: True если БД доступна, False в противном случае
    """
    try:
        # Пробуем выполнить простой запрос через сессию
        async with db.AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
            await session.commit()
        return True
    except Exception as e:
        logger.error(f"Ошибка при проверке доступности БД: {e}")
        return False


async def ensure_db_connection(db: Any, max_retries: int = 3) -> bool:
    """Проверяет и восстанавливает подключение к БД при необходимости

    Args:
        db: Подключение к базе данных
        max_retries: Максимальное количество попыток переподключения

    Returns:
        bool: True если подключение восстановлено, False в противном случае
    """
    for attempt in range(max_retries):
        try:
            if await check_db_availability(db):
                return True

            logger.warning(f"Попытка {attempt + 1}/{max_retries} переподключения к БД...")
            
            # Закрываем текущее подключение
            if hasattr(db, 'shutdown'):
                await db.shutdown()
            
            await asyncio.sleep(5)  # Ждем 5 секунд перед следующей попыткой

            # Пробуем переподключиться
            new_db = await DB_run()
            if await check_db_availability(new_db):
                # Обновляем глобальные переменные
                global_cache.db = new_db
                info("✅ Подключение к базе данных успешно восстановлено")
                return True

        except Exception as e:
            logger.error(f"Ошибка при попытке {attempt + 1} переподключения: {e}")

    logger.error(f"Не удалось восстановить подключение к БД после {max_retries} попыток")
    return False


async def periodic_db_check() -> None:
    """Периодически проверяет доступность базы данных"""
    while True:
        try:
            await asyncio.sleep(1800)  # Проверяем каждые 30 минут

            if not global_cache.db:
                logger.error("Отсутствует подключение к БД")
                continue

            if not await check_db_availability(global_cache.db):
                logger.warning("БД недоступна, пытаемся переподключиться...")
                if await ensure_db_connection(global_cache.db):
                    # Отправляем уведомление в Telegram
                    info("✅ Подключение к базе данных успешно восстановлено")
                else:
                    # Отправляем уведомление об ошибке
                    error("⚠️ Не удалось восстановить подключение к базе данных после нескольких попыток")

        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Ошибка в periodic_db_check: {e}")


async def init_db_connection() -> Optional[DB_run]:
    try:
        db = await DB_run()
        if await check_db_availability(db):
            # Обновляем глобальные переменные
            global_cache.db = db
            info("✅ Подключение к базе данных успешно восстановлено")
            return db
    except Exception as e:
        error(f"Ошибка при запуске базы данных: {e}")
    finally:
        if db:
            await db.shutdown()
    return None
