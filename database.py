import os
from datetime import date
from decimal import Decimal

from sqlalchemy import URL, Numeric, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


database_url = os.getenv("DATABASE_URL") or URL.create(
    "postgresql+psycopg",
    username=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
    host=os.getenv("POSTGRES_HOST", "localhost"),
    database=os.environ["POSTGRES_DB"],
)
engine = create_engine(database_url, pool_pre_ping=True)


class Base(DeclarativeBase):
    pass


class Conversion(Base):
    __tablename__ = "conversions"

    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    rate_date: Mapped[date]
    nominal: Mapped[int]
    rate_rub: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    total_rub: Mapped[Decimal] = mapped_column(Numeric(18, 2))
