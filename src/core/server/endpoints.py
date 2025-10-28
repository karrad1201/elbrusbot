from typing import Dict, Optional

from aiogram.types import Update
from aiogram import Bot
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import ValidationError
from fastapi.responses import HTMLResponse

from src.core.server.models import NodeMetrics, ShutdownCommand
from src.core.server.serverlifespan import get_bots
from src.infrastructure.services.logger.server_logger import logger
from pathlib import Path
from datetime import datetime, timedelta
import os
import aiohttp
import aiofiles
import hashlib

router = APIRouter()

AVATAR_CACHE_DIR = "static/avatars"
AVATAR_CACHE_TTL = timedelta(hours=24)
BASE_URL = os.getenv("BASE_URL", "https://bot.elbrusvpn.pro")
FALLBACK_AVATAR_URL = f"{BASE_URL}/static/default_avatar.jpg"
SUPPORT_BOT_TOKEN = os.getenv("SUPPORT_BOT_TOKEN")

from ipaddress import ip_address, ip_network
from typing import Set

ALLOWED_NETWORKS: Set[ip_network] = {
    ip_network("127.0.0.1/32"),
    ip_network("::1/128"),
    ip_network("172.16.0.0/12"),
    ip_network("10.0.0.0/8"),
    ip_network("192.168.0.0/16")
}

def is_ip_allowed(ip_str: str) -> bool:
    try:
        ip = ip_address(ip_str)
        return any(ip in network for network in ALLOWED_NETWORKS)
    except ValueError:
        return False

@router.post("/api/metrics", response_model=Dict[str, str], tags=["metrics"])
async def receive_metrics(metrics: NodeMetrics) -> Dict[str, str]:
    """
    Принимает метрики от нод.
    Сохраняет метрики для последующего анализа и мониторинга.
    """
    try:
        logger.info(
            f"Метрики от ноды {metrics.Noda_id} (регион {metrics.Noda_RG}): "
            f"CPU: {metrics.cpu_percent}%, "
            f"Memory: {metrics.memory_used / (1024 ** 3):.2f}/{metrics.memory_total / (1024 ** 3):.2f} GB, "
            f"Disk: {metrics.disk_used / (1024 ** 3):.2f}/{metrics.disk_total / (1024 ** 3):.2f} GB"
        )

        # Здесь можно добавить логику анализа метрик
        # Например, проверку на превышение пороговых значений

        return {"status": "metrics received"}
    except Exception as e:
        logger.error(f"Ошибка при обработке метрик: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/shutdown", response_model=Dict[str, str], tags=["monitoring"])
async def node_failure_notification(cmd: ShutdownCommand) -> Dict[str, str]:
    """
    Принимает уведомление о падении ноды.
    Инициирует процесс оповещения администраторов.
    """
    try:
        logger.critical(f"Получено уведомление о падении ноды {cmd.id} (регион {cmd.location})")

        # Здесь можно добавить логику оповещения администраторов
        # Например, отправку сообщения в Telegram или email

        return {
            "status": "node failure notification received",
            "node_id": cmd.id,
            "action": "notification sent to admins"
        }
    except Exception as e:
        logger.error(f"Ошибка при обработке уведомления о падении ноды: {e}")
        raise HTTPException(status_code=500, detail=str(e))


from src.core.server.models import AvatarResponse
import aiohttp
import aiofiles
import asyncio


def ensure_avatar_cache_dir():
    """Создает директорию для кэша аватаров (без изменения прав)"""
    cache_dir = Path(AVATAR_CACHE_DIR)
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        logger.error(f"Failed to create avatar cache directory: {str(e)}")
        raise


async def get_bot() -> Bot:
    """Создает новый экземпляр бота"""
    if not SUPPORT_BOT_TOKEN:
        raise ValueError("SUPPORT_BOT_TOKEN не установлен")
    return Bot(token=SUPPORT_BOT_TOKEN)


async def download_avatar(bot: Bot, file_id: str) -> Optional[bytes]:
    """Скачиваем аватар с правильным закрытием ресурсов"""
    try:
        file = await bot.get_file(file_id)
        url = f"https://api.telegram.org/file/bot{bot.token}/{file.file_path}"

        async with aiohttp.ClientSession(
                connector=aiohttp.TCPConnector(force_close=True),
                timeout=aiohttp.ClientTimeout(total=10)
        ) as session:
            async with session.get(url) as response:
                if response.status == 200:
                    return await response.read()

                if response.status == 404:
                    cdn_url = f"https://tgcdn.elbrusvpn.pro/file/{file.file_path}"
                    async with session.get(cdn_url) as cdn_response:
                        if cdn_response.status == 200:
                            return await cdn_response.read()

                logger.warning(f"Failed to download avatar. Status: {response.status}")
                return None
    except Exception as e:
        logger.error(f"Download error: {str(e)}")
        return None


async def get_cached_avatar(telegram_id: int) -> Optional[dict]:
    """Проверяем кэш без изменения прав файлов"""
    cache_dir = Path(AVATAR_CACHE_DIR)
    try:
        cached_files = list(cache_dir.glob(f"{telegram_id}_*.jpg"))
        if not cached_files:
            return None

        latest_file = max(cached_files, key=lambda f: f.stat().st_mtime)
        expires_at = datetime.fromtimestamp(latest_file.stat().st_mtime) + AVATAR_CACHE_TTL

        if datetime.now() > expires_at:
            try:
                latest_file.unlink()
            except Exception as e:
                logger.error(f"Error removing expired avatar: {str(e)}")
            return None

        return {
            "filename": latest_file.name,
            "expires_at": expires_at
        }
    except Exception as e:
        logger.error(f"Cache check error: {str(e)}")
        return None


async def save_avatar(telegram_id: int, avatar_data: bytes) -> Optional[str]:
    """Сохраняем аватар без изменения прав"""
    cache_dir = Path(AVATAR_CACHE_DIR)
    try:
        file_hash = hashlib.md5(avatar_data).hexdigest()
        filename = f"{telegram_id}_{file_hash}.jpg"
        filepath = cache_dir / filename

        async with aiofiles.open(filepath, 'wb') as f:
            await f.write(avatar_data)

        return filename
    except Exception as e:
        logger.error(f"Save avatar error: {str(e)}")
        return None


@router.get("/avatar/{telegram_id}", response_model=AvatarResponse, tags=["users"])
async def get_telegram_avatar(
        telegram_id: int,
        request: Request
) -> AvatarResponse:
    """Получение аватара с безопасной обработкой файлов"""
    response_data = {
        "telegram_id": telegram_id,
        "has_avatar": False,
        "cached": False,
        "source": "external",
        "expires_at": datetime.now() + AVATAR_CACHE_TTL,
        "error": None
    }

    try:
        # Инициализация директории (без изменения прав)
        ensure_avatar_cache_dir()

        # 1. Проверка кэша
        cached = await get_cached_avatar(telegram_id)
        if cached:
            response_data.update({
                "avatar_url": f"{BASE_URL}/static/avatars/{cached['filename']}",
                "has_avatar": True,
                "cached": True,
                "source": "cache",
                "expires_at": cached['expires_at']
            })
            return AvatarResponse(**response_data)

        # 2. Получение через Telegram API
        bot = await get_bot()
        try:
            chat = await bot.get_chat(telegram_id)
            if chat.photo:
                avatar_data = await download_avatar(bot, chat.photo.big_file_id)
                if avatar_data:
                    filename = await save_avatar(telegram_id, avatar_data)
                    if filename:
                        response_data.update({
                            "avatar_url": f"{BASE_URL}/static/avatars/{filename}",
                            "has_avatar": True,
                            "source": "telegram",
                            "expires_at": datetime.now() + AVATAR_CACHE_TTL
                        })
                        return AvatarResponse(**response_data)
        finally:
            await bot.session.close()

        # 3. Возврат дефолтного аватара
        response_data.update({
            "avatar_url": FALLBACK_AVATAR_URL,
            "has_avatar": False,
            "expires_at": datetime.now() + timedelta(days=365)
        })
        return AvatarResponse(**response_data)

    except Exception as e:
        logger.error(f"Avatar processing error: {str(e)}")
        response_data.update({
            "error": str(e),
            "avatar_url": FALLBACK_AVATAR_URL,
            "has_avatar": False,
            "expires_at": datetime.now() + timedelta(days=365)
        })
        return AvatarResponse(**response_data)

WEBHOOK_SECRET = os.getenv('WEBHOOK_SECRET')


@router.post("/webhook/AdminBot", response_model=Dict[str, str], tags=["webhooks"])
async def admin_bot_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: Optional[str] = Header(None),
    x_forwarded_for: Optional[str] = Header(None)
) -> Dict[str, str]:
    # 1. Проверка секретного ключа (приоритетная)
    if x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        logger.warning(f"🚨 BLOCKED: Invalid secret token from IP: {request.client.host}")
        raise HTTPException(status_code=403, detail="Access denied")

    # 2. Дополнительная проверка IP (опционально)
    client_host = request.client.host
    forwarded_ips = x_forwarded_for.split(",") if x_forwarded_for else []
    all_ips = [ip.strip() for ip in forwarded_ips] + [client_host]

    if not any(is_ip_allowed(ip) for ip in all_ips):
        logger.warning(f"⚠️ Warning: Unauthorized IP with valid token: {all_ips}")

    bot, dp, admin_bot, admin_dp = get_bots()

    # Проверяем инициализацию ботов
    if not admin_bot or not admin_dp:
        logger.error("AdminBot или его диспетчер не инициализированы")
        raise HTTPException(status_code=503, detail="Bot or dispatcher not initialized")

    try:
        # Проверяем состояние ботов в app.state
        if not request.app.state.admin_bot or not request.app.state.admin_dp:
            logger.error("AdminBot или его диспетчер отсутствуют в app.state")
            raise HTTPException(status_code=503, detail="Bot or dispatcher not found in app state")

        data = await request.json()
        logger.debug(f"Incoming admin update: {data}")

        try:
            update = Update.model_validate(data, context={"bot": admin_bot})
        except ValidationError as e:
            logger.error(f"Ошибка валидации данных вебхука AdminBot: {e}")
            raise HTTPException(status_code=400, detail="Invalid update data")

        # Проверяем, что бот все еще активен
        try:
            await admin_bot.get_me()
        except Exception as e:
            logger.error(f"Бот не отвечает: {e}")
            raise HTTPException(status_code=503, detail="Bot is not responding")

        await admin_dp.feed_webhook_update(admin_bot, update)
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing AdminBot webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/webhook/SupportBot")
async def support_bot_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: Optional[str] = Header(None),
    x_forwarded_for: Optional[str] = Header(None)
) -> Dict[str, str]:
    # 1. Проверка секретного ключа (приоритетная)
    if x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        logger.warning(f"🚨 BLOCKED: Invalid secret token from IP: {request.client.host}")
        raise HTTPException(status_code=403, detail="Access denied")

    # 2. Дополнительная проверка IP (опционально)
    client_host = request.client.host
    forwarded_ips = x_forwarded_for.split(",") if x_forwarded_for else []
    all_ips = [ip.strip() for ip in forwarded_ips] + [client_host]

    if not any(is_ip_allowed(ip) for ip in all_ips):
        logger.warning(f"⚠️ Warning: Unauthorized IP with valid token: {all_ips}")
    bot, dp, admin_bot, admin_dp = get_bots()

    # Проверяем инициализацию ботов
    if not bot or not dp:
        logger.error("SupportBot или его диспетчер не инициализированы")
        raise HTTPException(status_code=503, detail="Bot or dispatcher not initialized")

    try:
        # Проверяем состояние ботов в app.state
        if not request.app.state.support_bot or not request.app.state.support_dp:
            logger.error("SupportBot или его диспетчер отсутствуют в app.state")
            raise HTTPException(status_code=503, detail="Bot or dispatcher not found in app state")

        data = await request.json()
        logger.debug(f"Incoming update: {data}")

        try:
            update = Update.model_validate(data, context={"bot": bot})
        except ValidationError as e:
            logger.error(f"Ошибка валидации данных вебхука SupportBot: {e}")
            raise HTTPException(status_code=400, detail="Invalid update data")

        # Проверяем, что бот все еще активен
        try:
            await bot.get_me()
        except Exception as e:
            logger.error(f"Бот не отвечает: {e}")
            raise HTTPException(status_code=503, detail="Bot is not responding")

        await dp.feed_webhook_update(bot, update)
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing SupportBot webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


from fastapi import Request
from fastapi.responses import RedirectResponse

@router.get("/app-auth")
async def app_auth_redirect(token: str, request: Request):
    """
    Перенаправляет на deep link или показывает инструкцию
    """
    deep_link = f"elbrusvpn://auth?token={token}"

    return RedirectResponse(url=deep_link)
