from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Bot tokens
    BOT_TOKEN: str
    ADMIN_BOT_TOKEN: str
    SUPPORT_BOT_TOKEN: str
    
    # Webhook settings
    USE_WEBHOOK: bool = False
    DOMAIN: Optional[str] = None
    WEBHOOK_BASE_URL: Optional[str] = None
    WEBHOOK_SUPPORT_PATH: str = "/webhook/SupportBot"
    WEBHOOK_ADMIN_PATH: str = "/webhook/AdminBot"
    
    # API settings
    API_BASE_URL: str
    
    # Database settings
    MYSQL_HOST: str = "mysql"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "elbrus"
    MYSQL_PASSWORD: str = "elbrus"
    MYSQL_DATABASE: str = "elbrus_vpn"
    
    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings() 