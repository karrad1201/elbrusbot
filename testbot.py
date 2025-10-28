from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.webhook.aiohttp_server import SimpleRequestHandler
import uvicorn
import logging

# Конфигурация
BOT_TOKEN = "8193681728:AAEO3fEScoLZtiQb_K_rpMXhJoW31JrWtF0"
WEBHOOK_PATH = "/webhook"
WEBHOOK_URL = "http://localhost:8000" + WEBHOOK_PATH  # Замените на ваш реальный URL
LOCAL_API_SERVER = "http://localhost:8081"  # Ваш локальный telegram-bot-api

# Инициализация Aiogram
local_server = TelegramAPIServer.from_base(LOCAL_API_SERVER)
session = AiohttpSession(api=local_server)
bot = Bot(token=BOT_TOKEN, session=session)
dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("Привет! Бот работает через FastAPI + вебхук!")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Установка вебхука при старте
    await bot.set_webhook(
        url=WEBHOOK_URL,
        drop_pending_updates=True
    )
    logging.info("Бот запущен, вебхук установлен")

    yield

    # Удаление вебхука при завершении
    await bot.delete_webhook()
    logging.info("Вебхук удалён")


# Инициализация FastAPI с lifespan
app = FastAPI(lifespan=lifespan)


@app.post(WEBHOOK_PATH)
async def bot_webhook(request: Request):
    # Обработчик вебхука для FastAPI
    update = await request.json()
    telegram_update = types.Update(**update)
    await dp.feed_update(bot=bot, update=telegram_update)
    return {"status": "ok"}


# Регистрация обработчика вебхука
webhook_handler = SimpleRequestHandler(dispatcher=dp, bot=bot)
app.router.add_route(WEBHOOK_PATH, webhook_handler.handle)

if __name__ == "__main__":
    # Запуск FastAPI через uvicorn
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
    )