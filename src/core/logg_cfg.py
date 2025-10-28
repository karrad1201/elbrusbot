import logging
import logging.handlers
import os
import asyncio
from typing import Callable, Any, Optional
from aiogram import Bot
from aiogram.types import Message
import traceback
import sys
from logging.handlers import RotatingFileHandler

TG = 5
logging.addLevelName(TG, 'TG')

# Настройка базового логгера
logger = logging.getLogger('app')
logger.setLevel(logging.DEBUG)

# Создаем форматтер
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# Создаем обработчик для файла
log_dir = '/tmp/logs'
os.makedirs(log_dir, exist_ok=True)

file_handler = RotatingFileHandler(
    os.path.join(log_dir, 'app.log'),
    maxBytes=10*1024*1024,  # 10MB
    backupCount=5,
    encoding='utf-8'
)
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(formatter)

# Создаем обработчик для консоли
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(formatter)

# Добавляем обработчики к логгеру
logger.addHandler(file_handler)
logger.addHandler(console_handler)

__all__ = [
    'setup_logger', 'lg',
    'info', 'warn', 'debug', 'error', 'critical',
    'TG', 'send_message', 'logging', 'TelegramLogHandler'
]

# Определяем уровни логирования и функции-обертки
def debug(msg: str, *args: Any, **kwargs: Any) -> None:
    logger.debug(msg, *args, **kwargs)

def info(msg: str, *args: Any, **kwargs: Any) -> None:
    logger.info(msg, *args, **kwargs)

def warn(msg: str, *args: Any, **kwargs: Any) -> None:
    logger.warning(msg, *args, **kwargs)

def error(msg: str, *args: Any, **kwargs: Any) -> None:
    logger.error(msg, *args, **kwargs)

def critical(msg: str, *args: Any, **kwargs: Any) -> None:
    logger.critical(msg, *args, **kwargs)

# Telegram handler
class TelegramLogHandler(logging.Handler):
    def __init__(self, bot: Bot, chat_id: int):
        super().__init__()
        self.bot = bot
        self.chat_id = chat_id
        self._queue = asyncio.Queue()
        self._task: Optional[asyncio.Task] = None
        self._callback: Optional[Callable] = None

    def setCallback(self, callback: Callable) -> None:
        self._callback = callback

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            # Используем put_nowait, чтобы не блокировать логгер
            self._queue.put_nowait(msg)
        except Exception as e:
            if self._callback:
                self._callback(e)

    async def _worker(self) -> None:
        """Фоновый worker для обработки сообщений"""
        while True:
            try:
                msg = await self._queue.get()
                await self.bot.send_message(self.chat_id, msg)
            except asyncio.CancelledError:
                # Если задача отменена, завершаем worker
                break
            except Exception as e:
                if self._callback:
                    self._callback(e)

    async def start(self) -> None:
        """Запускает worker для отправки сообщений"""
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._worker())

    async def stop(self) -> None:
        """Останавливает worker и ожидает завершения всех задач"""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        # Очищаем оставшиеся сообщения из очереди
        while not self._queue.empty():
            try:
                msg = self._queue.get_nowait()
                await self.bot.send_message(self.chat_id, msg)
            except Exception as e:
                if self._callback:
                    self._callback(e)


# Функция для отправки сообщений в Telegram
async def send_message(bot: Bot, chat_id: int, text: str) -> None:
    try:
        await bot.send_message(chat_id, text)
    except Exception as e:
        logger.error(f"Ошибка отправки сообщения в Telegram: {e}")


class TelegramHandler(logging.Handler):
    def __init__(self, send_func: Callable[[str], Any]):
        super().__init__()
        self.send_func = send_func
        self._queue = asyncio.Queue()
        self._task = None

    def emit(self, record):
        if record.levelno == TG:
            text = self.format(record)
            # Добавляем в очередь вместо прямого вызова
            asyncio.create_task(self._queue.put(text))

    async def start(self):
        """Запускаем обработчик сообщений"""
        self._task = asyncio.create_task(self._worker())

    async def _worker(self):
        """Фоновый worker для обработки сообщений"""
        while True:
            text = await self._queue.get()
            try:
                await self.send_func(text)
                logging.info(f"Сообщение отправлено: {text}")
            except Exception as e:
                logging.error(f"Ошибка отправки: {e}")


async def setup_logger(send_func: Callable[[str], Any] = None):
    """Настраивает логгер с поддержкой отправки сообщений в Telegram
    
    Args:
        send_func: Функция для отправки сообщений в Telegram
        
    Returns:
        Tuple[logging.Logger, Optional[TelegramHandler]]: Логгер и обработчик для Telegram
    """
    logger = logging.getLogger()
    logger.setLevel(5)

    formatter = logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s")

    if send_func:
        tg_handler = TelegramHandler(send_func)
        tg_handler.setLevel(TG)
        tg_handler.setFormatter(formatter)
        logger.addHandler(tg_handler)
        # Возвращаем и хендлер тоже, чтобы можно было запустить
        return logger, tg_handler

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    return logger, None
