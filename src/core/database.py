from pathlib import Path
import os

from sqlalchemy import create_engine, Column, Integer, String, Text, JSON, LargeBinary
from sqlalchemy.orm import declarative_base, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
Base = declarative_base()


def resolve_data_dir(data_dir: Path | str | None = None) -> Path:
    """Resolve the D&D data directory relative to PROJECT_ROOT, independent of CWD."""
    raw = data_dir if data_dir is not None else os.getenv("DND_DATA_DIR", "data")
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


def resolve_database_url(db_path: str | None = None) -> str:
    """Resolve the SQLAlchemy DB URL explicitly, defaulting to PROJECT_ROOT/dnd_state.db."""
    if db_path:
        return db_path
    env_url = os.getenv("DND_DATABASE_URL", "").strip()
    if env_url:
        return env_url
    default_file = (PROJECT_ROOT / "dnd_state.db").resolve()
    return f"sqlite:///{default_file.as_posix()}"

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


class ArtworkBlob(Base):
    """Content-addressed, decoded and sanitized local raster assets."""
    __tablename__ = "artwork_blobs"
    digest = Column(String(64), primary_key=True)
    media_type = Column(String(32), nullable=False)
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    content = Column(LargeBinary, nullable=False)


class ArtworkLibraryEntry(Base):
    """Explicitly reusable artwork, shared between worlds of one campaign."""
    __tablename__ = "artwork_library"
    id = Column(String, primary_key=True)
    campaign_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    kind = Column(String, nullable=False)
    digest = Column(String(64), nullable=False)
    
def add_chat_message(db, role: str, content: str):
    msg = ConversationLog(role=role, content=content)
    db.add(msg)
    db.commit()

def get_recent_history(db, limit: int = 10):
    # Returns last N messages in chronological order
    messages = db.query(ConversationLog).order_by(ConversationLog.id.desc()).limit(limit).all()
    return messages[::-1]

def init_db(db_path: str | None = None):
    url = resolve_database_url(db_path)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return SessionLocal()
