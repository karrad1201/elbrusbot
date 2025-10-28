import logging
from os import getenv

# Настройка логгера
logger = logging.getLogger('bot_support')
logger.setLevel(logging.DEBUG)

# Создаем форматтер
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# Создаем обработчик для вывода в консоль
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)
console_handler.setFormatter(formatter)

# Добавляем обработчик к логгеру
logger.addHandler(console_handler)

# ID администратора для уведомлений
admin_id = int(getenv('ADMIN_ID', 0))

# Уровни логирования
# LOG_ERROR = logging.ERROR
# LOG_INFO = logging.INFO
# LOG_WARN = logging.WARNING
# LOG_DEBUG = logging.DEBUG

# async def send_message(bot: Bot, chat_id: int, text: str) -> None:
#     """Отправляет сообщение в указанный чат"""
#     try:
#         await bot.send_message(chat_id=chat_id, text=text)
#     except Exception as e:
#         logger.error(f"Ошибка отправки сообщения: {str(e)}")

__all__ = ['admin_id', 'logger']
