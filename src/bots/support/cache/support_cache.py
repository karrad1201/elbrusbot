import asyncio
import time
from typing import Dict, Any, Optional, List, Set, Tuple

from src.core.logg_cfg import info, error


class SupportCache:
    def __init__(self) -> None:
        self.cache = {
            'active_appeals': {},
            'banned_users': set(),
            'notification_users': set(),
            'photos': {},
            'last_update': None
        }
        self._cache_lock = asyncio.Lock()
        self._message_cache_lock = asyncio.Lock()
        self.message_cache: List[Dict[str, Any]] = []
        self.MAX_MESSAGE_CACHE_SIZE = 100
        self.PHOTO_CACHE_TTL = 1800  # 30 минут
        self.MAX_PHOTO_CACHE_SIZE = 50
        self.CACHE_CLEANUP_INTERVAL = 300
        self._cache_initialized = False
        info("Инициализация кэша поддержки")

    async def initialize(self) -> None:
        """Инициализирует кэш"""
        if self._cache_initialized:
            return

        try:
            async with self._cache_lock:
                # Убедимся, что все необходимые ключи существуют и имеют правильный тип
                if 'notifications' not in self.cache:
                    self.cache['notifications'] = set()
                if 'banned_users' not in self.cache:
                    self.cache['banned_users'] = set()
                if 'active_appeals' not in self.cache:
                    self.cache['active_appeals'] = {}
                if 'photos' not in self.cache:
                    self.cache['photos'] = {}
                if 'notification_users' not in self.cache:
                    self.cache['notification_users'] = set()

                # Проверяем типы данных
                if not isinstance(self.cache['notification_users'], set):
                    self.cache['notification_users'] = set()
                if not isinstance(self.cache['banned_users'], set):
                    self.cache['banned_users'] = set()

                # Добавляем timestamp последнего обновления
                self.cache['last_update'] = time.time()

                self._cache_initialized = True
                info(f"Кэш инициализирован. Состояние notification_users: {self.cache['notification_users']}")
        except Exception as e:
            error(f"Ошибка при инициализации кэша: {str(e)}")
            raise

    async def cleanup_cache(self) -> None:
        """Очищает устаревшие данные из кэша"""
        try:
            async with self._cache_lock:
                current_time = time.time()

                # Очищаем устаревшие фото
                if 'photos' in self.cache:
                    self.cache['photos'] = {
                        file_id: data for file_id, data in self.cache['photos'].items()
                        if current_time - data['timestamp'] < self.PHOTO_CACHE_TTL
                    }

                    if len(self.cache['photos']) > self.MAX_PHOTO_CACHE_SIZE:
                        sorted_photos = sorted(
                            self.cache['photos'].items(),
                            key=lambda x: x[1]['timestamp']
                        )
                        self.cache['photos'] = dict(sorted_photos[-self.MAX_PHOTO_CACHE_SIZE:])

        except Exception as e:
            error(f"Ошибка при очистке кэша: {str(e)}")

    async def cache_photo(self, file_id: str, file_info: Dict[str, Any]) -> None:
        """Кэширует информацию о фотографии"""
        try:
            async with self._cache_lock:
                if len(self.cache['photos']) >= self.MAX_PHOTO_CACHE_SIZE:
                    oldest_photo = min(
                        self.cache['photos'].items(),
                        key=lambda x: x[1]['timestamp']
                    )
                    del self.cache['photos'][oldest_photo[0]]

                self.cache['photos'][file_id] = {
                    'file_info': file_info,
                    'timestamp': time.time()
                }
        except Exception as e:
            error(f"Ошибка при кэшировании фото: {str(e)}")

    async def get_cached_photo(self, file_id: str) -> Optional[Dict[str, Any]]:
        """Получает информацию о фотографии из кэша"""
        try:
            async with self._cache_lock:
                photo_data = self.cache['photos'].get(file_id)
                if photo_data and time.time() - photo_data['timestamp'] < self.PHOTO_CACHE_TTL:
                    photo_data['timestamp'] = time.time()
                    return photo_data['file_info']
                return None
        except Exception as e:
            error(f"Ошибка при получении фото из кэша: {str(e)}")
            return None

    async def add_message_to_cache(self, message_data: Dict[str, Any]) -> None:
        """Добавляет сообщение в кэш"""
        async with self._message_cache_lock:
            if len(self.message_cache) >= self.MAX_MESSAGE_CACHE_SIZE:
                return True  # Сигнал для сброса кэша
            self.message_cache.append(message_data)
            return False

    def get_message_cache(self) -> List[Dict[str, Any]]:
        """Получает кэш сообщений"""
        return self.message_cache.copy()

    def clear_message_cache(self) -> None:
        """Очищает кэш сообщений"""
        self.message_cache = []

    async def update_notification_users(self, users: Set[int]) -> None:
        """Обновляет кэш пользователей с уведомлениями"""
        try:
            async with self._cache_lock:
                # Создаем новое множество
                new_users = set(users)

                # Очищаем текущий кэш
                if 'notification_users' not in self.cache:
                    self.cache['notification_users'] = set()
                else:
                    self.cache['notification_users'].clear()

                # Добавляем новые значения
                self.cache['notification_users'].update(new_users)

                info(f"Обновлен кэш уведомлений. Пользователи: {new_users}")
                info(f"Текущее состояние кэша уведомлений: {self.cache['notification_users']}")

                # Проверяем, что данные действительно обновились
                if not self.cache['notification_users'] and new_users:
                    error("Кэш уведомлений не обновился!")
                    # Пробуем принудительно обновить
                    self.cache['notification_users'] = new_users.copy()
                    info(f"Кэш уведомлений принудительно обновлен: {self.cache['notification_users']}")

                # Проверяем, что кэш действительно содержит нужные значения
                for user_id in new_users:
                    if user_id not in self.cache['notification_users']:
                        error(f"ID пользователя {user_id} не добавлен в кэш!")
                        self.cache['notification_users'].add(user_id)
                        info(f"ID пользователя {user_id} принудительно добавлен в кэш")

                # Обновляем timestamp
                self.cache['last_update'] = time.time()
        except Exception as e:
            error(f"Ошибка при обновлении кэша уведомлений: {str(e)}")
            raise

    async def update_banned_users(self, users: Set[int]) -> None:
        """Обновляет кэш забаненных пользователей"""
        async with self._cache_lock:
            self.cache['banned_users'] = users

    async def update_active_appeals(self, appeals: Dict[str, Dict[str, Any]]) -> None:
        """Обновляет кэш активных обращений"""
        async with self._cache_lock:
            self.cache['active_appeals'] = appeals

    async def is_notification_enabled(self, user_id: int) -> bool:
        """Проверяет, включены ли уведомления для пользователя"""
        try:
            async with self._cache_lock:
                # Проверяем наличие множества notification_users
                if 'notification_users' not in self.cache:
                    error("Множество notification_users отсутствует в кэше")
                    return False

                # Проверяем, что notification_users является множеством
                if not isinstance(self.cache['notification_users'], set):
                    error(f"notification_users не является множеством: {type(self.cache['notification_users'])}")
                    return False

                is_enabled = user_id in self.cache['notification_users']
                info(f"Проверка уведомлений для пользователя {user_id}: {is_enabled}")
                info(f"Текущее состояние кэша уведомлений: {self.cache['notification_users']}")
                return is_enabled
        except Exception as e:
            error(f"Ошибка при проверке уведомлений: {str(e)}")
            return False

    async def is_banned(self, user_id: int) -> bool:
        """Проверяет, забанен ли пользователь"""
        async with self._cache_lock:
            return user_id in self.cache['banned_users']

    async def get_active_appeal(self, user_id: int) -> Optional[Tuple[int, Dict[str, Any]]]:
        """Получает активное обращение пользователя из кэша"""
        async with self._cache_lock:
            for appeal_id_str, data in self.cache['active_appeals'].items():
                if user_id == data['user_id'] or user_id == data.get('agent_id'):
                    return int(appeal_id_str), data

    async def add_user(self, user_id: int, username: str = None):
        try:
            if 'users' not in self.cache:
                self.cache['users'] = {}
            self.cache['users'][user_id] = {
                'username': username,
                'added_at': time.time()
            }
            info(f"Добавлен пользователь в кэш: {user_id}")
        except Exception as e:
            error(f"Ошибка при добавлении пользователя в кэш: {str(e)}")

    async def remove_user(self, user_id: int):
        try:
            if 'users' in self.cache and user_id in self.cache['users']:
                del self.cache['users'][user_id]
                info(f"Удален пользователь из кэша: {user_id}")
        except Exception as e:
            error(f"Ошибка при удалении пользователя из кэша: {str(e)}")

    async def get_user(self, user_id: int):
        try:
            if 'users' in self.cache and user_id in self.cache['users']:
                return self.cache['users'][user_id]
            return None
        except Exception as e:
            error(f"Ошибка при получении пользователя из кэша: {str(e)}")
            return None