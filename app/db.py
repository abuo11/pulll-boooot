from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import DATABASE_URL, DB_SSL

engine = create_async_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    connect_args={"ssl": True} if DB_SSL else {},
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
