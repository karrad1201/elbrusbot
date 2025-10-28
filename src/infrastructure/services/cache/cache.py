import asyncio
from datetime import datetime
from typing import TypedDict, Dict, Any, Optional, List, Set
import json
import os

from aiogram import Bot

from src.infrastructure.services.logger.server_logger import logger

# Получаем абсолютный путь к директории infrastructure
INFRASTRUCTURE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KNOWLEDGE_BASE_PATH = os.path.join(INFRASTRUCTURE_ROOT, 'data', 'knowbase.json')

class SupportBotCache(TypedDict):
    active_appeals: Dict[str, Dict[str, Any]]
    banned_users: set[int]
    notification_users: set[int]
    last_update: Optional[float]


class AdminBotCache(TypedDict):
    admins: set[int]
    last_update: Optional[float]
    knowledge_base: List[Dict[str, str]]


class GlobalCacheDict(TypedDict):
    support_bot: SupportBotCache
    admin_bot: AdminBotCache
    db: Optional[Any]


class GlobalCache:
    def __init__(self):
        """Инициализирует глобальный кэш"""
        self._lock = asyncio.Lock()
        self._bot = None
        self.db = None
        self.knowledge_base = {}
        self.admin_bot = {
            'admins': set(),
            'last_update': 0,
            'knowledge_base': []
        }
        self.support_bot = {
            'active_appeals': {},
            'banned_users': set(),
            'notification_users': set(),
            'last_update': 0
        }
        logger.info("Глобальный кэш инициализирован")
        self._update_task: Optional[asyncio.Task] = None
        logger.info("Инициализация базы знаний")
        self._load_knowledge_base()
        logger.info(f"Текущее состояние базы знаний: {self.admin_bot['knowledge_base']}")

    def set_bot(self, bot: Bot) -> None:
        """Устанавливает бота в кэш"""
        self._bot = bot
        logger.info("Бот установлен в кэш")

    def _load_knowledge_base(self):
        """Загружает базу знаний из файла"""
        try:
            logger.info(f"Начинаем загрузку базы знаний из файла: {KNOWLEDGE_BASE_PATH}")
            with open(KNOWLEDGE_BASE_PATH, 'r', encoding='utf-8') as file:
                content = file.read().strip()
                logger.info(f"Прочитано содержимое файла: {content}")
                if not content:
                    logger.info("Файл базы знаний пуст, создаем тестовую статью")
                    self.admin_bot['knowledge_base'] = [{
                        'title': 'Как подключить VPN',
                        'link': 'https://example.com/vpn-setup'
                    }]
                    self._save_knowledge_base()
                else:
                    try:
                        data = json.loads(content)
                        logger.info(f"Распарсенный JSON: {data}")
                        articles = data.get('articles', [])
                        if articles:
                            self.admin_bot['knowledge_base'] = articles
                            logger.info(f"Загружено {len(articles)} статей из базы знаний: {articles}")
                        else:
                            logger.warning("В файле базы знаний нет статей, создаем тестовую статью")
                            self.admin_bot['knowledge_base'] = [{
                                'title': 'Как подключить VPN',
                                'link': 'https://example.com/vpn-setup'
                            }]
                            self._save_knowledge_base()
                    except json.JSONDecodeError as e:
                        logger.error(f"Ошибка при разборе JSON: {e}")
                        self.admin_bot['knowledge_base'] = [{
                            'title': 'Как подключить VPN',
                            'link': 'https://example.com/vpn-setup'
                        }]
                        self._save_knowledge_base()
        except FileNotFoundError:
            logger.warning(f"Файл базы знаний не найден: {KNOWLEDGE_BASE_PATH}, создаем тестовую статью")
            self.admin_bot['knowledge_base'] = [{
                'title': 'Как подключить VPN',
                'link': 'https://example.com/vpn-setup'
            }]
            self._save_knowledge_base()
        except Exception as e:
            logger.error(f"Неожиданная ошибка при загрузке базы знаний: {e}")
            self.admin_bot['knowledge_base'] = [{
                'title': 'Как подключить VPN',
                'link': 'https://example.com/vpn-setup'
            }]
            self._save_knowledge_base()

        # Проверяем, что база знаний инициализирована
        if 'knowledge_base' not in self.admin_bot or not self.admin_bot['knowledge_base']:
            logger.warning("База знаний не инициализирована, создаем тестовую статью")
            self.admin_bot['knowledge_base'] = [{
                'title': 'Как подключить VPN',
                'link': 'https://example.com/vpn-setup'
            }]
            self._save_knowledge_base()

        logger.info(f"Итоговое состояние базы знаний: {self.admin_bot['knowledge_base']}")

    def _save_knowledge_base(self):
        """Сохраняет базу знаний в файл"""
        try:
            logger.info(f"Сохраняем базу знаний в файл: {KNOWLEDGE_BASE_PATH}")
            # Создаем директорию, если она не существует
            os.makedirs(os.path.dirname(KNOWLEDGE_BASE_PATH), exist_ok=True)
            with open(KNOWLEDGE_BASE_PATH, 'w', encoding='utf-8') as file:
                json.dump({'articles': self.admin_bot['knowledge_base']}, file, ensure_ascii=False, indent=4)
            logger.info(f"Сохранено {len(self.admin_bot['knowledge_base'])} статей в базу знаний")
        except Exception as e:
            logger.error(f"Ошибка при сохранении базы знаний: {e}")

    def to_dict(self) -> GlobalCacheDict:
        """Преобразует кэш в словарь для передачи в bot_support"""
        return {
            'support_bot': self.support_bot,
            'admin_bot': self.admin_bot,
            'db': self.db
        }

    async def update_cache(self) -> None:
        """Обновляет все кэши с блокировкой"""
        if not self._bot:
            logger.error("Бот не инициализирован в кэше")
            return

        async with self._lock:
            try:
                # Обновляем кэш админов через базу данных
                if self.db:
                    try:
                        # Получаем всех админов
                        admins = await self.db.get_admins('all')
                        if admins:
                            # Обновляем кэш админов для AdminBot
                            self.admin_bot['admins'] = {int(admin['user_id']) for admin in admins if 'user_id' in admin}
                            self.admin_bot['last_update'] = datetime.now().timestamp()
                            logger.info(f"Кэш админов для AdminBot обновлен: {self.admin_bot['admins']}")

                            # Фильтруем админов с включенными уведомлениями для SupportBot
                            active_users = [admin for admin in admins if admin.get('show_appeals') == 1]
                            self.support_bot['notification_users'] = {int(user['user_id']) for user in active_users if 'user_id' in user}
                            self.support_bot['last_update'] = datetime.now().timestamp()

                            # Логируем информацию об админах в структурированном виде
                            admin_data = {
                                'admins': [
                                    {
                                        'id': admin['id'],
                                        'name': admin['name'],
                                        'role': admin['role'],
                                        'user_id': admin['user_id'],
                                        'show_appeals': bool(admin['show_appeals'])
                                    }
                                    for admin in admins
                                ]
                            }
                            logger.debug("Найдены админы: %s", admin_data)

                            # Логируем каждого админа отдельно
                            for admin in admins:
                                admin_info = {
                                    'id': admin['id'],
                                    'user_id': admin['user_id'],
                                    'role': admin['role'],
                                    'show_appeals': bool(admin['show_appeals'])
                                }
                                logger.debug("Админ: %s", admin_info)

                            # Логируем обновление кэша
                            cache_info = {
                                'notification_users': list(self.support_bot['notification_users']),
                                'count': len(self.support_bot['notification_users'])
                            }
                            logger.info("Кэш уведомлений обновлен: %s", cache_info)
                    except Exception as e:
                        logger.error(f"Ошибка обновления кэша уведомлений: {e}")

                # Обновляем кэш поддержки
                if self._bot:
                    try:
                        # Обновляем кэш активных обращений
                        active_appeals = await self.db.get_active_appeals()
                        if active_appeals:
                            self.support_bot['active_appeals'] = {
                                str(appeal['id']): appeal for appeal in active_appeals
                            }
                            logger.info(f"Кэш активных обращений обновлен: {len(active_appeals)} обращений")

                        # Обновляем кэш забаненных пользователей
                        banned_users = await self.db.get_banned_users()
                        if banned_users:
                            self.support_bot['banned_users'] = {int(user['user_id']) for user in banned_users if 'user_id' in user}
                            logger.info(f"Кэш забаненных пользователей обновлен: {len(banned_users)} пользователей")

                        self.support_bot['last_update'] = datetime.now().timestamp()
                    except Exception as e:
                        logger.error(f"Ошибка обновления кэша поддержки: {e}")

            except Exception as e:
                logger.error(f"Ошибка обновления кэшей: {e}")
                raise

    async def start_periodic_update(self, interval: int = 60) -> None:
        """Запускает периодическое обновление кэша"""
        if self._update_task is not None:
            logger.warning("Обновление кэша уже запущено")
            return

        async def _update_loop() -> None:
            while True:
                try:
                    await self.update_cache()
                except Exception as e:
                    logger.error(f"Ошибка в цикле обновления кэша: {e}")
                await asyncio.sleep(interval)

        self._update_task = asyncio.create_task(_update_loop())
        logger.info(f"Запущено периодическое обновление кэша (интервал: {interval}с)")

    async def stop_periodic_update(self) -> None:
        """Останавливает периодическое обновление кэша"""
        if self._update_task is not None:
            self._update_task.cancel()
            try:
                await self._update_task
            except asyncio.CancelledError:
                logger.info("Обновление кэша остановлено")
            self._update_task = None

    async def get_knowledge_base(self) -> List[Dict[str, str]]:
        """Получает список статей из базы знаний"""
        async with self._lock:
            articles = self.admin_bot['knowledge_base']
            logger.info(f"Получено {len(articles)} статей из базы знаний")
            return articles

    async def add_knowledge_base_article(self, title: str, link: str) -> None:
        """Добавляет новую статью в базу знаний"""
        async with self._lock:
            # Проверяем, существует ли уже статья с такой ссылкой
            if any(article['link'] == link for article in self.admin_bot['knowledge_base']):
                logger.info(f"Статья с ссылкой {link} уже существует")
                return

            self.admin_bot['knowledge_base'].append({
                'title': title,
                'link': link
            })
            logger.info(f"Добавлена новая статья: {title}")
            self._save_knowledge_base()

    async def remove_knowledge_base_article(self, link: str) -> None:
        """Удаляет статью из базы знаний по ссылке"""
        async with self._lock:
            old_count = len(self.admin_bot['knowledge_base'])
            self.admin_bot['knowledge_base'] = [
                article for article in self.admin_bot['knowledge_base']
                if article['link'] != link
            ]
            new_count = len(self.admin_bot['knowledge_base'])
            if old_count != new_count:
                logger.info(f"Удалена статья с ссылкой {link}")
                self._save_knowledge_base()
            else:
                logger.info(f"Статья с ссылкой {link} не найдена")


global_cache = GlobalCache()
nodes_cache: List[Dict[str, Any]] = []
ping_results: Dict[str, Dict[str, Any]] = {}
