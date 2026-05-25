from sqlalchemy import create_engine, Column, Integer, String, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

Base = declarative_base()

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, index=True)
    discord_id = Column(String, unique=True, index=True)
    name = Column(String, index=True)
    stats = Column(JSON)

class CampaignState(Base):
    __tablename__ = "campaign_state"
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, unique=True, index=True)
    value = Column(JSON)

class ConversationLog(Base):
    __tablename__ = "chat_history"
    id = Column(Integer, primary_key=True, index=True)
    role = Column(String)
    content = Column(Text)
    timestamp = Column(Integer)

class WorldEntityData(Base):
    """Fallback SQLite store for world entities (used by SnapshotManager)."""
    __tablename__ = "world_entities"
    id = Column(String, primary_key=True, index=True)
    entity_type = Column(String, index=True)
    parent_id = Column(String, nullable=True, index=True)
    data = Column(JSON)
    
def add_chat_message(db, role: str, content: str):
    msg = ConversationLog(role=role, content=content)
    db.add(msg)
    db.commit()

def get_recent_history(db, limit: int = 10):
    # Returns last N messages in chronological order
    messages = db.query(ConversationLog).order_by(ConversationLog.id.desc()).limit(limit).all()
    return messages[::-1]

def init_db(db_path: str = "sqlite:///e:/ai/dnd/dnd_state.db"):
    engine = create_engine(db_path, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return SessionLocal()
