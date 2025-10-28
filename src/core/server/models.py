from pydantic import BaseModel, Field
from typing import Optional


class NodeMetrics(BaseModel):
    """Модель метрик от нод"""
    Noda_RG: str = Field(...,
                         description="Регион ноды",
                         example="europe-west")
    Noda_id: str = Field(...,
                         description="Уникальный идентификатор ноды",
                         example="node-123")
    cpu_percent: float = Field(...,
                               ge=0,
                               le=100,
                               description="Процент использования CPU",
                               example=45.2)
    memory_used: int = Field(...,
                             ge=0,
                             description="Использованная память в байтах",
                             example=8589934592)
    memory_total: int = Field(...,
                              ge=0,
                              description="Общая память в байтах",
                              example=17179869184)
    disk_used: int = Field(...,
                           ge=0,
                           description="Использованное место на диске в байтах",
                           example=536870912000)
    disk_total: int = Field(...,
                            ge=0,
                            description="Общее место на диске в байтах",
                            example=1073741824000)
    timestamp: int = Field(...,
                           ge=0,
                           description="Временная метка в Unix timestamp",
                           example=1625097600)


class ShutdownCommand(BaseModel):
    """Модель уведомления о падении ноды"""
    id: str = Field(...,
                    description="Идентификатор упавшей ноды",
                    example="node-123")
    location: str = Field(...,
                          description="Локация/регион упавшей ноды",
                          example="europe-west")
    reason: Optional[str] = Field(None,
                                  description="Причина падения (если известна)",
                                  example="hardware failure")


from datetime import datetime
from typing import Literal
class AvatarResponse(BaseModel):
    telegram_id: int
    avatar_url: Optional[str] = Field(None, description="URL аватара (может быть None)")
    has_avatar: bool
    cached: bool = False
    source: Literal["cache", "telegram", "external"] = "external"
    expires_at: datetime
    error: Optional[str] = None