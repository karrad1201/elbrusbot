import aiomysql
import pymysql
from os import getenv
from typing import Optional, Dict, Any
import datetime
from datetime import timedelta
import os
import asyncio

from dotenv import load_dotenv
from sqlalchemy import text, select, update, delete, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from .models import Base, Appeal, Admin, Message, \
    BannedUser  # Импортируем базовую модель и модели Appeal, Admin и Message, а также BannedUser
from src.core.logg_cfg import info, warn, error  # Абсолютный импорт


class Database:
    def __init__(self):
        self.engine = None
        self.AsyncSessionLocal = None
        # Использование абсолютного пути для .env файла
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
        load_dotenv(os.path.join(project_root, '.env'))

    async def ensure_connection(self) -> bool:
        """Проверяет и устанавливает соединение с БД"""
        try:
            if not self.engine:
                DATABASE_URL = (
                    f"mysql+aiomysql://{getenv('MYSQL_USER', 'elbrus')}:"
                    f"{getenv('MYSQL_PASSWORD', 'elbrus')}@"
                    f"{getenv('MYSQL_HOST', 'mysql')}:3306/"
                    f"{getenv('MYSQL_DATABASE', 'elbrus_vpn')}"
                )
                self.engine = create_async_engine(DATABASE_URL, echo=False, pool_recycle=3600)
                self.AsyncSessionLocal = async_sessionmaker(self.engine, expire_on_commit=False, class_=AsyncSession)
                
                # Создаем таблицы, если они не существуют
                async with self.engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)

                # Добавляем небольшую задержку после создания таблиц, чтобы дать БД время на полную готовность.
                await asyncio.sleep(2)

            return True
        except Exception as e:
            error(f"Ошибка подключения к БД: {e}", exc_info=True)
            return False

    async def get_session(self) -> AsyncSession:
        """Возвращает асинхронную сессию БД"""
        if not await self.ensure_connection():
            raise Exception("Нет подключения к БД")
        return self.AsyncSessionLocal()

    async def add_appeals(self, theme: str, name: str or None, description: str, user_id: int) -> dict:
        """Добавляет новое обращение"""
        try:
            async with self.AsyncSessionLocal() as session:
                new_appeal = Appeal(
                    name=name,
                    user_id=user_id,
                    theme=theme,
                    description=description,
                    status="open"
                )
                session.add(new_appeal)
                await session.commit()
                await session.refresh(new_appeal)
                
                return {
                    'id': new_appeal.id,
                    'name': new_appeal.name,
                    'user_id': new_appeal.user_id,
                    'theme': new_appeal.theme,
                    'description': new_appeal.description,
                    'status': new_appeal.status,
                    'created_at': new_appeal.created_at.isoformat() if new_appeal.created_at else None
                }

        except Exception as e:
            error(f"Ошибка при добавлении обращения: {str(e)}", exc_info=True)
            return {"error": str(e)}

    async def get_admins(self, role: str = 'all'):
        """Получает список админов"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = select(Admin)
                if role != 'all':
                    stmt = stmt.where(Admin.role == role)
                
                result = await session.execute(stmt)
                admins = result.scalars().all()
            
            if not admins:
                warn(f"Админы с ролью '{role}' не найдены")
            
            # Преобразуем объекты Admin в словари
            return [admin.to_dict() for admin in admins]

        except Exception as e:
            error(f"Ошибка при получении списка админов. Исключение: {e}", exc_info=True)
            return []

    async def accept_appeal(self, appeal_id: int, agent_id: int = None) -> dict:
        """Принимает обращение в работу"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    update(Appeal)
                    .where(Appeal.id == appeal_id, Appeal.status == "open")
                    .values(status="in_progress")
                )
                if agent_id:
                    stmt = stmt.values(agent_id=agent_id)
                
                result = await session.execute(stmt)
                await session.commit()

                if result.rowcount == 0:
                    warn(f"Обращение {appeal_id} не найдено или уже обрабатывается")
                    return {"error": 418}

                updated_appeal = await session.get(Appeal, appeal_id)
                return {
                    "success": True,
                    "appeal": updated_appeal.to_dict() if updated_appeal else None
                }

        except Exception as e:
            error(f"Ошибка при обновлении обращения {appeal_id}: {str(e)}", exc_info=True)
            return {"error": str(e)}

    async def add_message(self, appeal_id: int, user_id: int, message_id: int,
                          text: str, is_notification: bool = False) -> bool:
        """Добавляет сообщение в БД"""
        try:
            async with self.AsyncSessionLocal() as session:
                new_message = Message(
                    appeal_id=appeal_id,
                    user_id=user_id,
                    text=text,
                    message_id=message_id,
                    is_from_admin=is_notification
                )
                session.add(new_message)
                await session.commit()
                return True
        except Exception as e:
            error(f"Error adding message: {str(e)}", exc_info=True)
            return False

    async def get_notification_messages(self, appeal_id: int) -> list:
        """Получает список уведомлений для обращения"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    select(Message.user_id, Message.message_id)
                    .where(Message.appeal_id == appeal_id, Message.is_from_admin == True)
                )
                result = await session.execute(stmt)
                return [{
                    'user_id': row.user_id,
                    'message_id': row.message_id
                } for row in result.all()]
        except Exception as e:
            error(f"Error getting notification messages: {str(e)}", exc_info=True)
            return []

    async def update_appeal_status(self, appeal_id: int, status: str) -> bool:
        """Обновляет статус обращения"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    update(Appeal)
                    .where(Appeal.id == appeal_id)
                    .values(status=status)
                )
                await session.execute(stmt)
                await session.commit()
            return True
        except Exception as e:
            error(f"Error updating appeal status: {str(e)}", exc_info=True)
            return False

    async def delete_message(self, message_id: int) -> bool:
        """Удаляет сообщение"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = delete(Message).where(Message.message_id == message_id)
                await session.execute(stmt)
                await session.commit()
            return True
        except Exception as e:
            error(f"Error deleting message: {str(e)}", exc_info=True)
            return False

    async def get_appeal(self, appeal_id: int) -> dict:
        """Получает информацию об обращении"""
        try:
            async with self.AsyncSessionLocal() as session:
                appeal = await session.get(Appeal, appeal_id)
                if appeal:
                    return {
                        'id': appeal.id,
                        'name': appeal.name,
                        'user_id': appeal.user_id,
                        'theme': appeal.theme,
                        'description': appeal.description,
                        'status': appeal.status,
                        'agent_id': appeal.agent_id,
                        'created_at': appeal.created_at.isoformat() if appeal.created_at else None,
                    }
                return {}
        except Exception as e:
            error(f"Ошибка при получении обращения: {str(e)}", exc_info=True)
            return {}

    async def get_last_user_appeal(self, user_id: int) -> dict:
        """Получает последнее обращение пользователя"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    select(Appeal)
                    .where(Appeal.user_id == user_id)
                    .order_by(Appeal.created_at.desc())
                    .limit(1)
                )
                result = await session.execute(stmt)
                appeal = result.scalars().first()
                if appeal:
                    return appeal.to_dict()
                return {}
        except Exception as e:
            error(f"Ошибка при получении последнего обращения пользователя: {str(e)}", exc_info=True)
            return {}

    async def reset_user_appeal_cooldown(self, user_id: int) -> bool:
        """Сбрасывает кулдаун для пользователя, устанавливая created_at последнего обращения на старую дату."""
        try:
            async with self.AsyncSessionLocal() as session:
                # Находим последнее обращение пользователя
                stmt = (
                    select(Appeal)
                    .where(Appeal.user_id == user_id)
                    .order_by(Appeal.created_at.desc())
                    .limit(1)
                )
                result = await session.execute(stmt)
                appeal = result.scalars().first()

                if not appeal:
                    warn(f"Не найдено обращений для пользователя {user_id} для сброса кулдауна.")
                    return False

                # Обновляем created_at на старую дату (например, на год назад)
                new_created_at = datetime.datetime.now(datetime.timezone.utc) - timedelta(days=365)
                
                update_stmt = (
                    update(Appeal)
                    .where(Appeal.id == appeal.id)
                    .values(created_at=new_created_at)
                )
                await session.execute(update_stmt)
                await session.commit()
                info(f"Кулдаун для пользователя {user_id} успешно сброшен.")
                return True
        except Exception as e:
            error(f"Ошибка при сбросе кулдауна для пользователя {user_id}: {str(e)}", exc_info=True)
            return False

    async def get_active_appeals(self) -> list:
        """Получает список активных обращений"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = select(Appeal).where(Appeal.status.in_(["open", "in_progress"]))
                result = await session.execute(stmt)
                appeals = result.scalars().all()
                return [appeal.to_dict() for appeal in appeals]
        except Exception as e:
            error(f"Ошибка при получении активных обращений: {str(e)}", exc_info=True)
            return []

    async def ban_user(self, user_id: int) -> bool:
        """Банит пользователя"""
        try:
            async with self.AsyncSessionLocal() as session:
                # Проверяем, не забанен ли пользователь уже
                existing_ban = await session.execute(select(BannedUser).where(BannedUser.user_id == user_id))
                if existing_ban.scalars().first():
                    warn(f"Пользователь {user_id} уже забанен.")
                    return True

                new_ban = BannedUser(user_id=user_id)
                session.add(new_ban)
                await session.commit()
                info(f"Пользователь {user_id} забанен.")
                return True
        except Exception as e:
            error(f"Ошибка при бане пользователя {user_id}: {str(e)}", exc_info=True)
            return False

    async def unban_user(self, user_id: int) -> bool:
        """Разбанивает пользователя"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = delete(BannedUser).where(BannedUser.user_id == user_id)
                result = await session.execute(stmt)
                await session.commit()
                if result.rowcount == 0:
                    warn(f"Пользователь {user_id} не найден в списке забаненных.")
                    return False
                info(f"Пользователь {user_id} разбанен.")
                return True
        except Exception as e:
            error(f"Ошибка при разбане пользователя {user_id}: {str(e)}", exc_info=True)

    async def get_banned_users(self) -> list:
        """Получает список забаненных пользователей"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = select(BannedUser)
                result = await session.execute(stmt)
                banned_users = result.scalars().all()
                return [user.user_id for user in banned_users]
        except Exception as e:
            error(f"Ошибка при получении списка забаненных пользователей: {str(e)}", exc_info=True)
            return []

    async def get_user_appeal_history(self, user_id: int) -> list:
        """Получает историю обращений пользователя"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    select(Appeal)
                    .where(Appeal.user_id == user_id)
                    .order_by(Appeal.created_at.desc())
                )
                result = await session.execute(stmt)
                appeals = result.scalars().all()
                return [appeal.to_dict() for appeal in appeals]
        except Exception as e:
            error(f"Ошибка при получении истории обращений пользователя: {str(e)}", exc_info=True)
            return []

    async def new_agent(self, user_id: int, name: str):
        """Добавляет нового агента/админа"""
        try:
            async with self.AsyncSessionLocal() as session:
                # Проверяем, существует ли уже админ с таким user_id
                existing_admin = await session.execute(select(Admin).where(Admin.user_id == user_id))
                if existing_admin.scalars().first():
                    warn(f"Админ с user_id {user_id} уже существует.")
                    return {"error": "Админ с таким user_id уже существует."}

                new_admin = Admin(
                    user_id=user_id,
                    name=name,
                    role="agent"  # По умолчанию новый админ получает роль "agent"
                )
                session.add(new_admin)
                await session.commit()
                await session.refresh(new_admin)

                info(f"Добавлен новый админ: {new_admin.name} (ID: {new_admin.id})")
                return {"success": True, "admin": new_admin.to_dict()}
        except Exception as e:
            error(f"Ошибка при добавлении нового админа: {str(e)}", exc_info=True)
            return {"error": str(e)}

    async def curate_admin(self, admin_id: int, role: str) -> bool:
        """Обновляет роль админа или удаляет его"""
        try:
            async with self.AsyncSessionLocal() as session:
                if role == "ban":
                    # Сначала сбрасываем agent_id для всех обращений, назначенных этому админу
                    update_appeals_stmt = (
                        update(Appeal)
                        .where(Appeal.agent_id == admin_id)
                        .values(agent_id=None)
                    )
                    await session.execute(update_appeals_stmt)
                    info(f"Сброшен agent_id для обращений, назначенных админу {admin_id}.")
                    await session.commit() # Отдельный коммит для сброса agent_id

                    # Проверяем, сколько строк было обновлено
                    appeals_updated_count = await session.scalar(select(func.count()).where(Appeal.agent_id == admin_id))
                    info(f"Количество обращений с agent_id = {admin_id} после UPDATE: {appeals_updated_count}")

                    # Открываем новую сессию для удаления админа
                    try:
                        async with self.AsyncSessionLocal() as delete_session:
                            # Если роль 'ban', удаляем админа
                            stmt = delete(Admin).where(Admin.id == admin_id)
                            result = await delete_session.execute(stmt)
                            await delete_session.commit()
                            if result.rowcount == 0:
                                warn(f"Админ с ID {admin_id} не найден для удаления после сброса обращений.")
                                return False
                            info(f"Админ с ID {admin_id} успешно удален.")
                            return True
                    except Exception as delete_e:
                        error(f"Ошибка при удалении админа {admin_id} после сброса обращений: {str(delete_e)}", exc_info=True)
                        return False
                else:
                    # В противном случае обновляем роль
                    stmt = (
                        update(Admin)
                        .where(Admin.id == admin_id)
                        .values(role=role)
                    )
                    result = await session.execute(stmt)
                    await session.commit()

                    if result.rowcount == 0:
                        warn(f"Админ с ID {admin_id} не найден для обновления роли.")
                        return False
                    info(f"Роль админа {admin_id} обновлена на {role}.")
                    return True
        except Exception as e:
            error(f"Ошибка при обновлении роли админа {admin_id}: {str(e)}", exc_info=True)
            return False

    async def get_admin_by_user_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Получает информацию об админе по user_id"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = select(Admin).where(Admin.user_id == user_id)
                result = await session.execute(stmt)
                admin = result.scalars().first()
                if admin:
                    return admin.to_dict()
                return None
        except Exception as e:
            error(f"Ошибка при получении админа по user_id {user_id}: {str(e)}", exc_info=True)
            return None

    async def get_admin_by_id(self, admin_id: int) -> Optional[Dict[str, Any]]:
        """Получает информацию об админе по его внутреннему ID"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = select(Admin).where(Admin.id == admin_id)
                result = await session.execute(stmt)
                admin = result.scalars().first()
                if admin:
                    return admin.to_dict()
                return None
        except Exception as e:
            error(f"Ошибка при получении админа по ID {admin_id}: {str(e)}", exc_info=True)
            return None

    async def get_user_active_appeals(self, user_id: int) -> list:
        """Получает активные обращения пользователя (статус 'open' или 'in_progress')"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    select(Appeal)
                    .where(Appeal.user_id == user_id, Appeal.status.in_(["open", "in_progress"]))
                    .order_by(Appeal.created_at.desc())
                )
                result = await session.execute(stmt)
                appeals = result.scalars().all()
                return [appeal.to_dict() for appeal in appeals]
        except Exception as e:
            error(f"Ошибка при получении активных обращений пользователя: {str(e)}", exc_info=True)
            return []

    async def update_admin_settings(self, admin_id: int, show_appeals: bool = None) -> bool:
        """Обновляет настройки админа"""
        try:
            async with self.AsyncSessionLocal() as session:
                update_values = {}
                if show_appeals is not None:
                    update_values["show_appeals"] = 1 if show_appeals else 0

                if not update_values:
                    return False

                stmt = (
                    update(Admin)
                    .where(Admin.id == admin_id)
                    .values(**update_values)
                )
                result = await session.execute(stmt)
                await session.commit()

                if result.rowcount == 0:
                    warn(f"Админ с ID {admin_id} не найден или нечего обновлять.")
                    return False
                info(f"Настройки админа {admin_id} обновлены.")
                return True
        except Exception as e:
            error(f"Ошибка при обновлении настроек админа {admin_id}: {str(e)}", exc_info=True)
            return False

    async def shutdown(self):
        """Корректно закрывает все соединения"""
        if self.engine:
            await self.engine.dispose()

    async def get_open_appeals(self) -> list:
        """Получает список открытых обращений (статус 'open')"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = select(Appeal).where(Appeal.status == "open").order_by(Appeal.created_at.asc())
                result = await session.execute(stmt)
                appeals = result.scalars().all()
                return [appeal.to_dict() for appeal in appeals]
        except Exception as e:
            error(f"Ошибка при получении открытых обращений: {str(e)}", exc_info=True)
            return []

    async def get_agent_active_appeals(self, agent_id: int) -> list:
        """Получает список активных обращений, назначенных агенту"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    select(Appeal)
                    .where(Appeal.agent_id == agent_id, Appeal.status.in_(["in_progress"]))
                    .order_by(Appeal.created_at.desc())
                )
                result = await session.execute(stmt)
                appeals = result.scalars().all()
                return [appeal.to_dict() for appeal in appeals]
        except Exception as e:
            error(f"Ошибка при получении активных обращений агента {agent_id}: {str(e)}", exc_info=True)
            return []

    async def is_admin_active(self, user_id: int) -> bool:
        """Проверяет, является ли пользователь активным админом"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = select(Admin).where(Admin.user_id == user_id)
                result = await session.execute(stmt)
                admin = result.scalars().first()
                return admin is not None
        except Exception as e:
            error(f"Ошибка при проверке активности админа {user_id}: {str(e)}", exc_info=True)
            return False

    async def get_closed_appeals(self) -> list:
        """Получает список закрытых обращений"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = select(Appeal).where(Appeal.status == "closed").order_by(Appeal.created_at.desc())
                result = await session.execute(stmt)
                appeals = result.scalars().all()
                return [appeal.to_dict() for appeal in appeals]
        except Exception as e:
            error(f"Ошибка при получении истории обращений: {str(e)}", exc_info=True)
            return []

    async def close_appeal(self, appeal_id: int) -> bool:
        """Закрывает обращение"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    update(Appeal)
                    .where(Appeal.id == appeal_id)
                    .values(status="closed")
                )
                result = await session.execute(stmt)
                await session.commit()

                if result.rowcount == 0:
                    warn(f"Обращение {appeal_id} не найдено или уже закрыто.")
                    return False
                info(f"Обращение {appeal_id} успешно закрыто.")
                return True
        except Exception as e:
            error(f"Ошибка при закрытии обращения {appeal_id}: {str(e)}", exc_info=True)
            return False

    async def get_active_appeal_by_agent(self, agent_id: int) -> Optional[Dict[str, Any]]:
        """Получает активное обращение, которое обрабатывает агент"""
        try:
            async with self.AsyncSessionLocal() as session:
                stmt = (
                    select(Appeal)
                    .where(Appeal.agent_id == agent_id, Appeal.status == "in_progress")
                    .order_by(Appeal.created_at.desc())
                    .limit(1)
                )
                result = await session.execute(stmt)
                appeal = result.scalars().first()
                if appeal:
                    return appeal.to_dict()
                return None
        except Exception as e:
            error(f"Error getting active appeal by agent {agent_id}: {str(e)}", exc_info=True)
            return None


async def DB_run():
    """Инициализирует и возвращает экземпляр базы данных"""
    db = Database()
    
    try:
        await db.ensure_connection()
        info("База данных успешно инициализирована")
        return db
        
    except Exception as e:
        error(f"Ошибка инициализации базы данных: {str(e)}")
        if db.engine:
            await db.engine.dispose()
        raise
