from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from config import settings

engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

async def init_db():
    from models import User, Plan, Analysis, Payment
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Migrations para colunas novas (SQLite não suporta ALTER TABLE de outra forma)
        for col, definition in [
            ("cpf", "VARCHAR(14) DEFAULT ''"),
            ("terms_accepted", "BOOLEAN DEFAULT 0"),
        ]:
            try:
                await conn.execute(
                    __import__("sqlalchemy").text(f"ALTER TABLE users ADD COLUMN {col} {definition}")
                )
            except Exception:
                pass  # coluna já existe
