import asyncio
from aiogram.types import Message
from src.core.logg_cfg import info, error

async def delete_message_later(message: Message, delay: int = 5) -> None:
    """Удаляет сообщение через указанное количество секунд
    
    Args:
        message: Сообщение для удаления
        delay: Задержка в секундах перед удалением
    """
    try:
        await asyncio.sleep(delay)
        try:
            await message.delete()
            info(f"Сообщение {message.message_id} успешно удалено")
        except Exception as e:
            error(f"Не удалось удалить сообщение {message.message_id}: {str(e)}")
    except Exception as e:
        error(f"Ошибка в delete_message_later: {str(e)}") 