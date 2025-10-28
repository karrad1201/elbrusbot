import asyncio
from telebot import apihelper
from telebot.async_telebot import AsyncTeleBot

# Указываем адрес локального Telegram Bot API сервера
apihelper.API_URL = "http://localhost:8081/bot{0}/{1}"

# Токен вашего бота от BotFather
BOT_TOKEN = "YOUR_BOT_TOKEN"

# Создаём асинхронного бота
bot = AsyncTeleBot(BOT_TOKEN)

@bot.message_handler(commands=['start'])
async def start_handler(message):
    await bot.send_message(message.chat.id, "Привет! Бот подключён к локальному Telegram Bot API серверу.")

async def main():
    # Разлогиниваемся с официального API, чтобы переключиться на локальный сервер
    await bot.log_out()

    # Запускаем бота в режиме long polling, чтобы слушать обновления
    await bot.polling()

if __name__ == "__main__":
    asyncio.run(main())
