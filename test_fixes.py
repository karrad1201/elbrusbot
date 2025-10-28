#!/usr/bin/env python3
"""
Тестовый скрипт для проверки исправлений архитектуры ботов
"""

import asyncio
import os
import sys
from dotenv import load_dotenv

# Добавляем корневую директорию в путь
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.infrastructure.services.cache.cache import global_cache
from src.bots.support import bot_support
from src.bots.admin import bot_admin

async def test_bot_initialization():
    """Тестирует инициализацию ботов"""
    print("🧪 Тестирование инициализации ботов...")
    
    try:
        # Тестируем инициализацию SupportBot
        print("📱 Инициализация SupportBot...")
        support_bot, support_dp = await bot_support.init_bot(global_cache, use_webhook=False)
        print("✅ SupportBot успешно инициализирован")
        
        # Тестируем инициализацию AdminBot
        print("👨‍💼 Инициализация AdminBot...")
        admin_bot, admin_dp = await bot_admin.init_bot(global_cache, use_webhook=False)
        print("✅ AdminBot успешно инициализирован")
        
        # Проверяем, что боты отвечают
        print("🔍 Проверка работоспособности ботов...")
        support_me = await support_bot.get_me()
        admin_me = await admin_bot.get_me()
        
        print(f"✅ SupportBot: @{support_me.username} (ID: {support_me.id})")
        print(f"✅ AdminBot: @{admin_me.username} (ID: {admin_me.id})")
        
        # Закрываем сессии
        await support_bot.session.close()
        await admin_bot.session.close()
        
        print("🎉 Все тесты прошли успешно!")
        return True
        
    except Exception as e:
        print(f"❌ Ошибка при тестировании: {e}")
        return False

async def test_webhook_setup():
    """Тестирует настройку вебхуков"""
    print("\n🌐 Тестирование настройки вебхуков...")
    
    try:
        # Тестируем инициализацию с вебхуками
        print("📱 Инициализация SupportBot с вебхуком...")
        support_bot, support_dp = await bot_support.init_bot(global_cache, use_webhook=True)
        
        # Проверяем информацию о вебхуке
        webhook_info = await support_bot.get_webhook_info()
        print(f"📊 Информация о вебхуке: {webhook_info.url}")
        
        # Удаляем вебхук
        await support_bot.delete_webhook()
        await support_bot.session.close()
        
        print("✅ Тест вебхуков прошел успешно!")
        return True
        
    except Exception as e:
        print(f"❌ Ошибка при тестировании вебхуков: {e}")
        return False

async def main():
    """Основная функция тестирования"""
    print("🚀 Запуск тестов архитектуры ботов...")
    
    # Загружаем переменные окружения
    load_dotenv()
    
    # Проверяем наличие необходимых переменных
    required_vars = ['SUPPORT_BOT_TOKEN', 'ADMIN_BOT_TOKEN', 'TELEGRAM_BOT_API_URL']
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    
    if missing_vars:
        print(f"❌ Отсутствуют необходимые переменные окружения: {missing_vars}")
        return False
    
    print(f"🔧 Конфигурация:")
    print(f"   - TELEGRAM_BOT_API_URL: {os.getenv('TELEGRAM_BOT_API_URL')}")
    print(f"   - SUPPORT_BOT_TOKEN: {os.getenv('SUPPORT_BOT_TOKEN')[:10]}...")
    print(f"   - ADMIN_BOT_TOKEN: {os.getenv('ADMIN_BOT_TOKEN')[:10]}...")
    
    # Запускаем тесты
    init_success = await test_bot_initialization()
    webhook_success = await test_webhook_setup()
    
    if init_success and webhook_success:
        print("\n🎉 Все тесты прошли успешно! Архитектура исправлена.")
        return True
    else:
        print("\n❌ Некоторые тесты не прошли. Требуется дополнительная отладка.")
        return False

if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1) 