from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, SmallInteger, BigInteger
from sqlalchemy.orm import declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


class Appeal(Base):
    __tablename__ = "appeals"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=True)
    user_id = Column(BigInteger, index=True, nullable=False)
    theme = Column(String(255), nullable=False)
    description = Column(String(4000), nullable=False)
    status = Column(String(50), default="open", nullable=False, index=True)  # open, in_progress, closed, rejected
    agent_id = Column(Integer, ForeignKey("admins.id"), nullable=True)  # Assuming admins table exists
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Appeal(id={self.id}, user_id={self.user_id}, status='{self.status}')>"

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "user_id": self.user_id,
            "theme": self.theme,
            "description": self.description,
            "status": self.status,
            "agent_id": self.agent_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False, index=True)  # e.g., 'admin', 'support_agent'
    user_id = Column(BigInteger, unique=True, nullable=False)
    show_appeals = Column(SmallInteger, default=1, nullable=False)  # 0 or 1
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Admin(id={self.id}, user_id={self.user_id}, role='{self.role}')>"

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "user_id": self.user_id,
            "show_appeals": self.show_appeals,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    appeal_id = Column(Integer, ForeignKey("appeals.id"), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    text = Column(String(4000), nullable=False)
    message_id = Column(Integer, nullable=False)
    is_from_admin = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Message(id={self.id}, appeal_id={self.appeal_id}, user_id={self.user_id})>"

    def to_dict(self):
        return {
            "id": self.id,
            "appeal_id": self.appeal_id,
            "user_id": self.user_id,
            "text": self.text,
            "message_id": self.message_id,
            "is_from_admin": self.is_from_admin,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class BannedUser(Base):
    __tablename__ = "banned_users"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(BigInteger, unique=True, nullable=False)
    banned_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<BannedUser(id={self.id}, user_id={self.user_id})>"

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "banned_at": self.banned_at.isoformat() if self.banned_at else None,
        }
