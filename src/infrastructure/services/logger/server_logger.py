import json
from typing import Any
import logging
from .config import LOGGER_NAME, BOT_LOGGER, ADMIN_LOGGER, AIogram_LOGGER, DB_LOGGER, ROOT_LOGGER


def format_log_data(data: Any) -> str:
    """Форматирует данные для логов в читаемом виде"""
    if isinstance(data, (dict, list)):
        return json.dumps(data, ensure_ascii=False)
    return str(data)


class CustomFormatter(logging.Formatter):
    """Кастомный форматтер для логов"""

    def format(self, record):
        # Сохраняем оригинальное сообщение
        original_msg = record.msg

        # Если есть args, форматируем их
        if record.args:
            try:
                # Если args - это словарь или список, форматируем его
                if isinstance(record.args, (dict, list, tuple)):
                    # Если это кортеж с одним элементом, берем только первый элемент
                    if isinstance(record.args, tuple) and len(record.args) == 1:
                        if isinstance(record.args[0], str):
                            record.msg = f"{original_msg} {record.args[0]}"
                        else:
                            record.msg = f"{original_msg} {format_log_data(record.args[0])}"
                    else:
                        record.msg = f"{original_msg} {format_log_data(record.args)}"
                else:
                    # Для других типов используем стандартное форматирование
                    record.msg = original_msg % record.args
            except Exception:
                record.msg = original_msg
        else:
            # Если нет args, но сообщение содержит структурированные данные
            if isinstance(original_msg, (dict, list)):
                record.msg = format_log_data(original_msg)

        return super().format(record)


# --- НАСТРОЙКА ЛОГГИРОВАНИЯ ---

# Создаем обработчик с кастомным форматтером
console_handler = logging.StreamHandler()
console_handler.setFormatter(CustomFormatter(
    fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
))

# Создаем логгеры
logger = logging.getLogger(LOGGER_NAME)
bot_log = logging.getLogger(BOT_LOGGER)
admin_log = logging.getLogger(ADMIN_LOGGER)
aiogram_logger = logging.getLogger(AIogram_LOGGER)
db_logger = logging.getLogger(DB_LOGGER)
root_logger = logging.getLogger(ROOT_LOGGER)

# Отключаем все существующие обработчики и propagation для всех логгеров
for log in [logger, root_logger, aiogram_logger, bot_log, admin_log, db_logger]:
    log.handlers = []
    log.propagate = False

# Настраиваем MonitoringServer логгер
logger.addHandler(console_handler)
logger.setLevel(logging.INFO)

# Настраиваем логгеры для ботов
for bot_logger in [bot_log, admin_log]:
    bot_logger.addHandler(console_handler)
    bot_logger.setLevel(logging.INFO)

# Настраиваем логгер aiogram
aiogram_logger.addHandler(console_handler)
aiogram_logger.setLevel(logging.WARNING)  # Уменьшаем уровень логирования для aiogram

# Настраиваем логгер для базы данных
db_logger.addHandler(console_handler)
db_logger.setLevel(logging.INFO)

# Отключаем root логгер
root_logger.addHandler(console_handler)
root_logger.setLevel(logging.WARNING)
